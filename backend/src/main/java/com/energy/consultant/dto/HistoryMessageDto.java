package com.energy.consultant.dto;

import java.util.List;

public record HistoryMessageDto(
        String role,
        String content,
        String action,
        List<String> sources,
        Long latencyMs,
        Double confidence
) {
}
