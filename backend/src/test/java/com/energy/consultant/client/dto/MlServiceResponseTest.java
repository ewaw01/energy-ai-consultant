package com.energy.consultant.client.dto;

import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;
import tools.jackson.databind.json.JsonMapper;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNull;

class MlServiceResponseTest {

    private final JsonMapper mapper = JsonMapper.builder().build();

    @Test
    @DisplayName("ответ ml-service - snake_case latency_ms читается")
    void deserializesLatencyMs() {
        String json = """
                {
                  "text": "Можно, если кровля выдержит",
                  "action": "ANSWER",
                  "sources": ["20-products/23-solar.md"],
                  "confidence": 0.83,
                  "latency_ms": 1240,
                  "lead": null
                }
                """;

        MlServiceResponse response = mapper.readValue(json, MlServiceResponse.class);

        assertEquals("Можно, если кровля выдержит", response.text());
        assertEquals("ANSWER", response.action());
        assertEquals(1240L, response.latencyMs());
        assertEquals(0.83, response.confidence());
        assertEquals(1, response.sources().size());
        assertNull(response.lead());
    }
}
