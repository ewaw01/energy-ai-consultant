package com.energy.consultant.client.dto;

import com.energy.consultant.dto.LeadDto;
import com.fasterxml.jackson.annotation.JsonProperty;

import java.util.List;

public record MlServiceResponse(
        String text,
        String action,
        List<String> sources,
        double confidence,
        @JsonProperty("latency_ms") long latencyMs,
        LeadDto lead
) {
}
