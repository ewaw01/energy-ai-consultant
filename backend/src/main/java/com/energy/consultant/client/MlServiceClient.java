package com.energy.consultant.client;

import com.energy.consultant.dto.ChatRequest;
import com.energy.consultant.dto.ChatResponse;
import com.energy.consultant.exception.NotReadyException;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Component;

/**
 * Клиент к Python ml-service. Владелец — Ваня (задача 3.2, в паре с Вадимом).
 *
 * POST {ml-service.url}/answer по контракту docs/design/contracts.md §3.
 * Требования: таймаут (скорость — 15% оценки кейса), понятная ошибка наверх,
 * чтобы ChatService мог вернуть фронту корректный отказ, а не 500 без тела.
 */
@Component
public class MlServiceClient {

    private final String baseUrl;

    public MlServiceClient(@Value("${ml-service.url:http://localhost:8000}") String baseUrl) {
        this.baseUrl = baseUrl;
    }

    public ChatResponse answer(ChatRequest request) {
        throw new NotReadyException("MlServiceClient.answer", "Ваня", "3.2");
    }
}
