package com.energy.consultant.dto;

import java.util.List;

/**
 * Запрос к ml-service POST /answer. Контракт — docs/design/contracts.md §3.
 *
 * @param question последняя реплика пользователя
 * @param history  предыдущие реплики диалога
 */
public record ChatRequest(String question, List<MessageDto> history) {
}
