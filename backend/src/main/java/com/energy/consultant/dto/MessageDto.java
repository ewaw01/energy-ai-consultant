package com.energy.consultant.dto;

/**
 * Одна реплика диалога. Контракт — docs/design/contracts.md §1.
 *
 * @param role    "user" или "assistant"
 * @param content текст реплики
 */
public record MessageDto(String role, String content) {
}
