package com.energy.consultant.dto;

/**
 * Заявка менеджеру. Контракт — docs/design/contracts.md §4.
 *
 * @param name    ФИО клиента
 * @param phone   телефон
 * @param company название компании
 * @param summary резюме диалога: задача, что выяснили, что предложили
 */
public record LeadDto(String name, String phone, String company, String summary) {
}
