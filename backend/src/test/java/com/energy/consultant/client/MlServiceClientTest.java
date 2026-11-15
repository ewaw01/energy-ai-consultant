package com.energy.consultant.client;

import com.energy.consultant.client.dto.MlServiceResponse;
import com.energy.consultant.dto.ChatRequest;
import com.energy.consultant.dto.MessageDto;
import com.energy.consultant.exception.MlServiceException;
import com.sun.net.httpserver.HttpServer;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;

import java.io.OutputStream;
import java.net.InetSocketAddress;
import java.nio.charset.StandardCharsets;
import java.util.List;
import java.util.concurrent.atomic.AtomicInteger;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;

class MlServiceClientTest {

    private HttpServer server;
    private MlServiceClient client;

    private final AtomicInteger calls = new AtomicInteger();
    private volatile int failuresLeft;
    private volatile int failingStatus;
    private volatile String responseBody;

    @BeforeEach
    void setUp() throws Exception {
        server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        server.createContext("/answer", exchange -> {
            calls.incrementAndGet();

            int status = 200;
            String body = responseBody;
            if (failuresLeft > 0) {
                failuresLeft--;
                status = failingStatus;
                body = "{\"error\":\"fail\"}";
            }

            byte[] bytes = body.getBytes(StandardCharsets.UTF_8);
            exchange.getResponseHeaders().add("Content-Type", "application/json; charset=utf-8");
            exchange.sendResponseHeaders(status, bytes.length);
            try (OutputStream out = exchange.getResponseBody()) {
                out.write(bytes);
            }
        });
        server.start();

        client = new MlServiceClient("http://127.0.0.1:" + server.getAddress().getPort(), 5000,
                new tools.jackson.databind.ObjectMapper());
    }

    @AfterEach
    void tearDown() {
        server.stop(0);
    }

    @Test
    @DisplayName("ответ ml-service - успех, snake_case latency_ms читается")
    void answer_Success() {
        responseBody = """
                {"text":"Ответ","action":"ANSWER","sources":["23-solar.md"],
                 "confidence":0.8,"latency_ms":1240,"lead":null}
                """;

        MlServiceResponse response = client.answer(
                new ChatRequest("Вопрос", List.of(new MessageDto("user", "Вопрос"))));

        assertEquals("Ответ", response.text());
        assertEquals("ANSWER", response.action());
        assertEquals(1240L, response.latencyMs());
        assertEquals(1, calls.get());
    }

    @Test
    @DisplayName("ответ ml-service - 503 повторяется и затем успех")
    void answer_RetriesOn503() {
        failuresLeft = 2;
        failingStatus = 503;
        responseBody = """
                {"text":"Ответ","action":"ANSWER","sources":[],"confidence":0.8,"latency_ms":10,"lead":null}
                """;

        MlServiceResponse response = client.answer(new ChatRequest("Вопрос", List.of()));

        assertEquals("Ответ", response.text());
        assertEquals(3, calls.get());
    }

    @Test
    @DisplayName("ответ ml-service - 400 не повторяется")
    void answer_ClientErrorDoesNotRetry() {
        failuresLeft = 100;
        failingStatus = 400;

        assertThrows(MlServiceException.class, () -> client.answer(new ChatRequest("Вопрос", List.of())));
        assertEquals(1, calls.get());
    }
}
