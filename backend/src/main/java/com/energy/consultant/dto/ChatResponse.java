package com.energy.consultant.dto;

import java.util.List;

/**
 * Ответ ml-service и, транзитом, ответ фронтенду. Контракт — docs/design/contracts.md §1, §3.
 *
 * @param text       текст ответа клиенту
 * @param action     ANSWER | CLARIFY | HANDOFF | LEAD_FORM | STUB | ERROR
 * @param sources    документы базы знаний, использованные в ответе (режим отладки)
 * @param confidence уверенность 0..1
 * @param latencyMs  время формирования ответа (режим отладки)
 * @param lead       заявка менеджеру, если собрана; иначе null
 */
public record ChatResponse(String text, String action, List<String> sources,
                           double confidence, long latencyMs, LeadDto lead) {
}
