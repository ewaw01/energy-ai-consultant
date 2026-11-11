package com.energy.consultant.dto;

import java.time.Instant;
import java.util.UUID;

public record SessionDto(
        UUID id,
        Instant createdAt,
        long messageCount,
        boolean leadSubmitted
) {
}
