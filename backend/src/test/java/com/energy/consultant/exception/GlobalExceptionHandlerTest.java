package com.energy.consultant.exception;

import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;
import org.springframework.http.HttpMethod;
import org.springframework.http.ResponseEntity;
import org.springframework.web.servlet.resource.NoResourceFoundException;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNotNull;

class GlobalExceptionHandlerTest {

    private final GlobalExceptionHandler handler = new GlobalExceptionHandler();

    @Test
    @DisplayName("отсутствующий статический ресурс - 404, а не 500")
    void handleNoResource_ReturnsNotFound() {
        NoResourceFoundException exception =
                new NoResourceFoundException(HttpMethod.GET, "/favicon.ico", "not found");

        ResponseEntity<ErrorResponseDto> response = handler.handleNoResource(exception);

        assertEquals(404, response.getStatusCode().value());
        assertNotNull(response.getBody());
        assertEquals("Not found", response.getBody().message());
    }
}
