package com.energy.consultant.service;

import com.energy.consultant.dto.ChatResponse;
import com.energy.consultant.dto.LeadDto;
import com.energy.consultant.dto.MessageDto;
import com.energy.consultant.exception.NotReadyException;
import java.util.List;
import java.util.UUID;
import org.springframework.stereotype.Service;

/**
 * Логика диалогов и заявок. Владелец — Вадим (задача 3.2).
 *
 * Java НЕ знает про базу знаний и промпты: вопрос уходит в ml-service
 * (MlServiceClient), здесь — только сессии, история и заявки в Postgres.
 * История ВСЕХ сессий хранится, включая диалоги без заявки (кейс, п.5).
 */
@Service
public class ChatService {

    /** Новая сессия диалога (кнопка «Новый диалог» — полный сброс контекста). */
    public UUID newSession() {
        throw new NotReadyException("ChatService.newSession", "Вадим", "3.2");
    }

    /** Вопрос пользователя -> ml-service -> сохранение реплик -> ответ фронту. */
    public ChatResponse sendMessage(UUID sessionId, String question) {
        throw new NotReadyException("ChatService.sendMessage", "Вадим", "3.2");
    }

    /** История сессии для восстановления чата на фронтенде. */
    public List<MessageDto> history(UUID sessionId) {
        throw new NotReadyException("ChatService.history", "Вадим", "3.2");
    }

    /** Сохранение заявки менеджеру (ФИО, телефон, компания, резюме диалога). */
    public void saveLead(UUID sessionId, LeadDto lead) {
        throw new NotReadyException("ChatService.saveLead", "Вадим", "3.2");
    }
}
