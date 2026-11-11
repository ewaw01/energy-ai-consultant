package com.energy.consultant.dto;

import jakarta.validation.constraints.NotBlank;

public record LeadDto(
        @NotBlank String name,
        @NotBlank String phone,
        @NotBlank String company,
        @NotBlank String summary
) {
}
