package com.energy.consultant.client;

import com.energy.consultant.client.dto.MlServiceResponse;
import com.energy.consultant.dto.ChatRequest;
import com.energy.consultant.exception.NotReadyException;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Component;

/**
 * Клиент к Python ml-service. Владелец — Ваня (задача 3.2, в паре с Вадимом).
 *
 * POST {ml-service.url}/answer по контракту docs/design/contracts.md §3.
 * Ответ — MlServiceResponse: там snake_case latency_ms, маппинг в ChatResponse
 * делает ChatService. Требования: таймаут, ретраи на 429/5xx, понятная ошибка
 * наверх, чтобы ChatService вернул фронту корректный отказ, а не 500.
 */
@Component
public class MlServiceClient {

    private final String baseUrl;

    public MlServiceClient(@Value("${ml-service.url:http://localhost:8000}") String baseUrl) {
        this.baseUrl = baseUrl;
    }

    public MlServiceResponse answer(ChatRequest request) {
        throw new NotReadyException("MlServiceClient.answer", "Ваня", "3.2");
    }
}
