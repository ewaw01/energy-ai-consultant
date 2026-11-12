package com.energy.consultant.client;

import com.energy.consultant.client.dto.MlServiceResponse;
import com.energy.consultant.dto.ChatRequest;
import com.energy.consultant.exception.MlServiceException;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.MediaType;
import org.springframework.http.client.SimpleClientHttpRequestFactory;
import org.springframework.stereotype.Component;
import org.springframework.web.client.ResourceAccessException;
import org.springframework.web.client.RestClient;
import org.springframework.web.client.RestClientResponseException;

/**
 * Клиент к Python ml-service. Изначально зона Вани (задача 3.2), реализован
 * Вадимом по договорённости.
 *
 * POST {ml-service.url}/answer по контракту docs/design/contracts.md §3.
 * Ответ — MlServiceResponse: там snake_case latency_ms, маппинг в ChatResponse
 * делает ChatService. На 429/5xx и сетевые ошибки — ограниченное число
 * повторов, как требует регламент §9.
 */
@Component
public class MlServiceClient {
    private final Logger log = LoggerFactory.getLogger(MlServiceClient.class);

    private static final int MAX_ATTEMPTS = 3;
    private static final long RETRY_PAUSE_MS = 500;

    private final RestClient restClient;

    public MlServiceClient(
            @Value("${ml-service.url:http://localhost:8000}") String baseUrl,
            @Value("${ml-service.timeout-ms:60000}") int timeoutMs
    ) {
        SimpleClientHttpRequestFactory requestFactory = new SimpleClientHttpRequestFactory();
        requestFactory.setConnectTimeout(timeoutMs);
        requestFactory.setReadTimeout(timeoutMs);

        this.restClient = RestClient.builder()
                .baseUrl(baseUrl)
                .requestFactory(requestFactory)
                .build();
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
