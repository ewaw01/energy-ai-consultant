package com.energy.consultant.dto;

import java.time.Instant;
import java.util.UUID;

public record LeadResponseDto(
        Long id,
        UUID sessionId,
        String name,
        String phone,
        String company,
        String summary,
        Instant createdAt
) {
}
