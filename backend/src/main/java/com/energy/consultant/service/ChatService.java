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
import lombok.RequiredArgsConstructor;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.time.Instant;
import java.util.List;
import java.util.NoSuchElementException;
import java.util.UUID;

@Service
@RequiredArgsConstructor
public class ChatService {
    private final Logger log = LoggerFactory.getLogger(ChatService.class);
    private final DialogSessionRepository dialogSessionRepository;
    private final ChatMessageRepository chatMessageRepository;
    private final MlServiceClient mlServiceClient;

    private static final String ML_ERROR_REPLY =
            "Извините, сейчас не могу ответить. Попробуйте ещё раз или оставьте заявку — поможет специалист.";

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
