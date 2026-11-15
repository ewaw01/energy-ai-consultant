package com.energy.consultant.service;

import com.energy.consultant.client.MlServiceClient;
import com.energy.consultant.client.dto.MlServiceResponse;
import com.energy.consultant.dto.ChatRequest;
import com.energy.consultant.dto.ChatResponse;
import com.energy.consultant.dto.HistoryMessageDto;
import com.energy.consultant.dto.MessageDto;
import com.energy.consultant.dto.SessionDto;
import com.energy.consultant.entity.ChatMessage;
import com.energy.consultant.entity.DialogSession;
import com.energy.consultant.repository.ChatMessageRepository;
import com.energy.consultant.repository.DialogSessionRepository;
import tools.jackson.databind.JsonNode;
import lombok.RequiredArgsConstructor;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.servlet.mvc.method.annotation.SseEmitter;

import java.io.IOException;
import java.time.Instant;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.NoSuchElementException;
import java.util.UUID;
import java.util.concurrent.atomic.AtomicLong;
import java.util.concurrent.atomic.AtomicReference;

@Service
@RequiredArgsConstructor
public class ChatService {
    private final Logger log = LoggerFactory.getLogger(ChatService.class);
    private final DialogSessionRepository dialogSessionRepository;
    private final ChatMessageRepository chatMessageRepository;
    private final MlServiceClient mlServiceClient;

    private static final String ML_ERROR_REPLY =
            "Извините, сейчас не могу ответить. Попробуйте ещё раз или оставьте заявку — поможет специалист.";

    // Тайм-аут SSE-соединения с браузером: генерация ответа длится
    // десятки секунд, дефолтных 30 с мало.
    private static final long STREAM_TIMEOUT_MS = 180_000;

    @Transactional
    public UUID newSession() {
        log.info("called method newSession");

        DialogSession session = new DialogSession(UUID.randomUUID(), Instant.now(), false);
        dialogSessionRepository.save(session);

        return session.getId();
    }

    // Без @Transactional: внутри идёт HTTP-вызов ml-service, и держать
    // соединение с БД всё это время нельзя — при нескольких диалогах
    // закончится пул. Поэтому пара «вопрос + ответ» не атомарна: если
    // второе сохранение упадёт, в истории останется вопрос без ответа.
    public ChatResponse sendMessage(UUID sessionId, String question) {
        log.info("called method sendMessage");

        if (question == null || question.isBlank()) {
            throw new IllegalArgumentException("Question must not be empty");
        }

        findSession(sessionId);

        List<MessageDto> history = chatMessageRepository
                .findBySessionIdOrderByCreatedAtAscIdAsc(sessionId)
                .stream()
                .map(message -> new MessageDto(message.getRole(), message.getContent()))
                .toList();

        chatMessageRepository.save(new ChatMessage(
                null,
                sessionId,
                "user",
                question,
                Instant.now(),
                null,
                null,
                null,
                null
        ));

        ChatResponse response;
        try {
            response = toChatResponse(mlServiceClient.answer(new ChatRequest(question, history)));
        } catch (RuntimeException e) {
            log.error("ml-service failed: {}", e.getMessage());
            response = new ChatResponse(ML_ERROR_REPLY, "ERROR", List.of(), 0.0, 0L, null);
        }

        chatMessageRepository.save(new ChatMessage(
                null,
                sessionId,
                "assistant",
                response.text(),
                Instant.now(),
                response.action(),
                String.join("\n", response.sources()),
                response.latencyMs(),
                response.confidence()
        ));

        return response;
    }

    /**
     * Потоковый вариант sendMessage: ответ ml-service проксируется в браузер
     * по мере генерации (SSE: meta -> chunk* -> done | error, контракт §3.1).
     *
     * Сообщение пользователя сохраняется сразу (как в sendMessage), ответ
     * ассистента — по событию done/error из потока или при обрыве соединения
     * с ml-service (тогда в истории остаётся fallback-ответ с action=ERROR).
     * События приходят из потока HttpClient, поэтому общее состояние —
     * в Atomic-обёртках.
     */
    public SseEmitter sendMessageStream(UUID sessionId, String question) {
        log.info("called method sendMessageStream");

        if (question == null || question.isBlank()) {
            throw new IllegalArgumentException("Question must not be empty");
        }

        findSession(sessionId);

        List<MessageDto> history = chatMessageRepository
                .findBySessionIdOrderByCreatedAtAscIdAsc(sessionId)
                .stream()
                .map(message -> new MessageDto(message.getRole(), message.getContent()))
                .toList();

        chatMessageRepository.save(new ChatMessage(
                null,
                sessionId,
                "user",
                question,
                Instant.now(),
                null,
                null,
                null,
                null
        ));

        SseEmitter emitter = new SseEmitter(STREAM_TIMEOUT_MS);
        StringBuilder text = new StringBuilder();
        AtomicReference<String> action = new AtomicReference<>("ANSWER");
        AtomicReference<List<String>> sources = new AtomicReference<>(List.of());
        AtomicReference<Double> confidence = new AtomicReference<>(0.0);
        AtomicLong latencyMs = new AtomicLong(0);

        mlServiceClient.streamAnswer(new ChatRequest(question, history), new MlServiceClient.StreamConsumer() {
            @Override
            public void onEvent(String event, JsonNode payload) {
                switch (event) {
                    case "meta" -> {
                        action.set(payload.path("action").asText("ANSWER"));
                        List<String> found = new ArrayList<>();
                        payload.path("sources").forEach(node -> found.add(node.asText()));
                        sources.set(found);
                        confidence.set(payload.path("confidence").asDouble(0.0));
                        sendEvent(emitter, event, payload);
                    }
                    case "chunk" -> {
                        text.append(payload.path("text").asText(""));
                        sendEvent(emitter, event, payload);
                    }
                    case "done" -> {
                        latencyMs.set(payload.path("latency_ms").asLong(0));
                        String fullText = !text.isEmpty()
                                ? text.toString()
                                : payload.path("text").asText("");
                        saveAssistantMessage(sessionId, fullText, action.get(),
                                sources.get(), latencyMs.get(), confidence.get());
                        sendEvent(emitter, event, payload);
                        emitter.complete();
                    }
                    case "error" -> {
                        // Ядро «не падает никогда»: error-событие = fallback-ответ.
                        String fallbackAction = payload.path("action").asText("ERROR");
                        String fallbackText = payload.path("text").asText(ML_ERROR_REPLY);
                        latencyMs.set(payload.path("latency_ms").asLong(0));
                        saveAssistantMessage(sessionId, fallbackText, fallbackAction,
                                List.of(), latencyMs.get(), 0.0);
                        sendEvent(emitter, event, payload);
                        emitter.complete();
                    }
                    default -> {
                        // Неизвестные события игнорируем: контракт может вырасти.
                    }
                }
            }

            @Override
            public void onFailure(Throwable error) {
                log.error("ml-service stream failed: {}", error.getMessage());
                // Поток не открылся или оборвался: отдаём error-событие с
                // заглушкой — чат покажет вежливый ответ, а не зависнет.
                saveAssistantMessage(sessionId, ML_ERROR_REPLY, "ERROR", List.of(), 0L, 0.0);
                try {
                    emitter.send(SseEmitter.event().name("error").data(Map.of(
                            "text", ML_ERROR_REPLY,
                            "action", "ERROR",
                            "sources", List.of(),
                            "latency_ms", 0
                    )));
                } catch (Exception sendError) {
                    log.warn("sse send failed: {}", sendError.getMessage());
                }
                emitter.complete();
            }
        });

        return emitter;
    }

    @Transactional(readOnly = true)
    public List<HistoryMessageDto> history(UUID sessionId) {
        log.info("called method history");

        findSession(sessionId);

        return chatMessageRepository.findBySessionIdOrderByCreatedAtAscIdAsc(sessionId)
                .stream()
                .map(message -> new HistoryMessageDto(
                        message.getRole(),
                        message.getContent(),
                        message.getAction(),
                        splitSources(message.getSources()),
                        message.getLatencyMs(),
                        message.getConfidence()
                ))
                .toList();
    }

    @Transactional(readOnly = true)
    public List<SessionDto> findAllSessions() {
        log.info("called method findAllSessions");

        return dialogSessionRepository.findAllByOrderByCreatedAtDesc()
                .stream()
                .map(session -> new SessionDto(
                        session.getId(),
                        session.getCreatedAt(),
                        chatMessageRepository.countBySessionId(session.getId()),
                        session.isLeadSubmitted()
                ))
                .toList();
    }

    private DialogSession findSession(UUID sessionId) {
        return dialogSessionRepository.findById(sessionId).orElseThrow(
                () -> new NoSuchElementException("Session with id " + sessionId + " not found")
        );
    }

    private void saveAssistantMessage(UUID sessionId, String text, String action,
                                      List<String> sources, long latencyMs, double confidence) {
        chatMessageRepository.save(new ChatMessage(
                null,
                sessionId,
                "assistant",
                text,
                Instant.now(),
                action,
                String.join("\n", sources),
                latencyMs,
                confidence
        ));
    }

    private void sendEvent(SseEmitter emitter, String event, JsonNode payload) {
        try {
            emitter.send(SseEmitter.event().name(event).data(payload.toString()));
        } catch (IOException | IllegalStateException e) {
            // Клиент отключился — дальше слать некуда, генерация докрутится
            // до done/error и ответ сохранится в истории.
            log.warn("sse send failed: {}", e.getMessage());
        }
    }

    private ChatResponse toChatResponse(MlServiceResponse response) {
        return new ChatResponse(
                response.text(),
                response.action(),
                response.sources() == null ? List.of() : response.sources(),
                response.confidence(),
                response.latencyMs(),
                response.lead()
        );
    }

    private List<String> splitSources(String sources) {
        if (sources == null || sources.isBlank()) {
            return List.of();
        }
        return List.of(sources.split("\n"));
    }
}
