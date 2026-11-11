package com.energy.consultant.exception;

import java.time.LocalDateTime;

public record ErrorResponseDto(
        String message,
        String details,
        LocalDateTime timestamp
) {
}
