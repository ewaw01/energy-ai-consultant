package com.energy.consultant.client;

import com.energy.consultant.client.dto.MlServiceResponse;
import com.energy.consultant.dto.ChatRequest;
import com.energy.consultant.exception.MlServiceException;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.ObjectMapper;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.MediaType;
import org.springframework.http.client.SimpleClientHttpRequestFactory;
import org.springframework.stereotype.Component;
import org.springframework.web.client.ResourceAccessException;
import org.springframework.web.client.RestClient;
import org.springframework.web.client.RestClientResponseException;

import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.time.Duration;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.stream.Stream;

/**
 * Клиент к Python ml-service. Изначально зона Вани (задача 3.2), реализован
 * Вадимом по договорённости.
 *
 * POST {ml-service.url}/answer по контракту docs/design/contracts.md §3.
 * Ответ — MlServiceResponse: там snake_case latency_ms, маппинг в ChatResponse
 * делает ChatService. На 429/5xx и сетевые ошибки — ограниченное число
 * повторов, как требует регламент §9.
 *
 * POST {ml-service.url}/answer/stream — потоковый вариант (SSE, контракт
 * §3.1): события meta -> chunk* -> done | error приходят в StreamConsumer.
 * Используется чатом сайта, чтобы пользователь видел ответ по мере генерации.
 */
@Component
public class MlServiceClient {
    private final Logger log = LoggerFactory.getLogger(MlServiceClient.class);

    private static final int MAX_ATTEMPTS = 3;
    private static final long RETRY_PAUSE_MS = 500;

    private final RestClient restClient;
    private final HttpClient httpClient;
    private final ObjectMapper objectMapper;
    private final String baseUrl;
    private final int timeoutMs;
    // Разбор SSE-потока блокирует чтение тела — на виртуальных потоках,
    // чтобы не занимать селекторы HttpClient.
    private final ExecutorService streamExecutor = Executors.newVirtualThreadPerTaskExecutor();

    /** Обработчик событий потокового ответа ml-service (контракт §3.1). */
    public interface StreamConsumer {
        /** Событие из потока: meta | chunk | done | error и его JSON-полезная нагрузка. */
        void onEvent(String event, JsonNode payload);

        /** Транспортная ошибка: соединение не открылось или поток оборвался. */
        void onFailure(Throwable error);
    }

    public MlServiceClient(
            @Value("${ml-service.url:http://localhost:8000}") String baseUrl,
            @Value("${ml-service.timeout-ms:60000}") int timeoutMs,
            ObjectMapper objectMapper
    ) {
        SimpleClientHttpRequestFactory requestFactory = new SimpleClientHttpRequestFactory();
        requestFactory.setConnectTimeout(timeoutMs);
        requestFactory.setReadTimeout(timeoutMs);

        this.restClient = RestClient.builder()
                .baseUrl(baseUrl)
                .requestFactory(requestFactory)
                .build();
        this.httpClient = HttpClient.newBuilder()
                .connectTimeout(Duration.ofMillis(timeoutMs))
                .build();
        this.objectMapper = objectMapper;
        this.baseUrl = baseUrl;
        this.timeoutMs = timeoutMs;
    }

    public MlServiceResponse answer(ChatRequest request) {
        log.info("called method answer");

        RuntimeException lastError = null;
        for (int attempt = 1; attempt <= MAX_ATTEMPTS; attempt++) {
            try {
                return restClient.post()
                        .uri("/answer")
                        .contentType(MediaType.APPLICATION_JSON)
                        .body(request)
                        .retrieve()
                        .body(MlServiceResponse.class);
            } catch (RestClientResponseException e) {
                int status = e.getStatusCode().value();
                lastError = e;
                if (status != 429 && status < 500) {
                    throw new MlServiceException("ml-service ответил HTTP " + status, e);
                }
                log.warn("ml-service HTTP {}, попытка {} из {}", status, attempt, MAX_ATTEMPTS);
            } catch (ResourceAccessException e) {
                lastError = e;
                log.warn("ml-service недоступен: {}, попытка {} из {}", e.getMessage(), attempt, MAX_ATTEMPTS);
            }
            pause(attempt);
        }

        throw new MlServiceException("ml-service не ответил после " + MAX_ATTEMPTS + " попыток", lastError);
    }

    /**
     * Потоковый ответ: POST /answer/stream, разбор SSE-строк "data: {json}".
     * События приходят в consumer.onEvent по мере поступления; транспортные
     * ошибки — в consumer.onFailure. Метод асинхронный: возвращается сразу,
     * обработка идёт в потоке HttpClient. Без повторов: повторный запрос
     * продублировал бы уже отправленные чанки.
     */
    public void streamAnswer(ChatRequest request, StreamConsumer consumer) {
        log.info("called method streamAnswer");

        final HttpRequest httpRequest;
        try {
            httpRequest = HttpRequest.newBuilder()
                    .uri(URI.create(baseUrl + "/answer/stream"))
                    .timeout(Duration.ofMillis(timeoutMs))
                    .header("Content-Type", "application/json")
                    .POST(HttpRequest.BodyPublishers.ofString(objectMapper.writeValueAsString(request)))
                    .build();
        } catch (Exception e) {
            consumer.onFailure(e);
            return;
        }

        httpClient.sendAsync(httpRequest, HttpResponse.BodyHandlers.ofLines())
                .whenComplete((response, error) -> {
                    if (error != null) {
                        log.warn("ml-service stream: транспортная ошибка: {}", error.getMessage());
                        consumer.onFailure(error);
                        return;
                    }
                    if (response.statusCode() != 200) {
                        log.warn("ml-service stream: HTTP {}", response.statusCode());
                        consumer.onFailure(new MlServiceException(
                                "ml-service stream ответил HTTP " + response.statusCode(), null));
                        return;
                    }
                    // Future завершается по заголовкам, тело дочитывается
                    // лениво — события приходят по мере генерации. Чтение
                    // блокирующее, поэтому на виртуальном потоке.
                    streamExecutor.submit(() -> {
                        try (Stream<String> lines = response.body()) {
                            lines.forEach(line -> {
                                if (line == null || !line.startsWith("data:")) {
                                    return;
                                }
                                String data = line.substring("data:".length()).trim();
                                if (data.isEmpty()) {
                                    return;
                                }
                                try {
                                    JsonNode payload = objectMapper.readTree(data);
                                    consumer.onEvent(payload.path("event").asText(""), payload);
                                } catch (Exception parseError) {
                                    log.warn("ml-service stream: нечитаемое событие: {}", parseError.getMessage());
                                }
                            });
                        } catch (Exception streamError) {
                            log.warn("ml-service stream: поток оборвался: {}", streamError.getMessage());
                            consumer.onFailure(streamError);
                        }
                    });
                });
    }

    private void pause(int attempt) {
        if (attempt == MAX_ATTEMPTS) {
            return;
        }
        try {
            Thread.sleep(RETRY_PAUSE_MS * attempt);
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
        }
    }
}
