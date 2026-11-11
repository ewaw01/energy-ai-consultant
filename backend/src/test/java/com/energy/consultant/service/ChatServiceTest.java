package com.energy.consultant.service;

import com.energy.consultant.client.MlServiceClient;
import com.energy.consultant.client.dto.MlServiceResponse;
import com.energy.consultant.dto.ChatRequest;
import com.energy.consultant.dto.ChatResponse;
import com.energy.consultant.dto.SessionDto;
import com.energy.consultant.entity.ChatMessage;
import com.energy.consultant.entity.DialogSession;
import com.energy.consultant.exception.NotReadyException;
import com.energy.consultant.repository.ChatMessageRepository;
import com.energy.consultant.repository.DialogSessionRepository;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;
import org.mockito.InjectMocks;
import org.mockito.Mock;
import org.mockito.Mockito;
import org.mockito.junit.jupiter.MockitoExtension;

import java.time.Instant;
import java.util.List;
import java.util.NoSuchElementException;
import java.util.Optional;
import java.util.UUID;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

@ExtendWith(MockitoExtension.class)
class ChatServiceTest {

    @Mock
    private DialogSessionRepository dialogSessionRepository;

    @Mock
    private ChatMessageRepository chatMessageRepository;

    @Mock
    private MlServiceClient mlServiceClient;

    @InjectMocks
    private ChatService chatService;

    @Test
    @DisplayName("создание сессии - успешно")
    void newSession_Success() {
        UUID sessionId = chatService.newSession();

        assertNotNull(sessionId);
        Mockito.verify(dialogSessionRepository, Mockito.times(1)).save(Mockito.any(DialogSession.class));
    }

    @Test
    @DisplayName("сообщение - успешно, сохраняются вопрос и ответ")
    void sendMessage_Success() {
        UUID sessionId = UUID.randomUUID();
        DialogSession session = new DialogSession(sessionId, Instant.now(), false);

        Mockito.when(dialogSessionRepository.findById(sessionId)).thenReturn(Optional.of(session));
        Mockito.when(chatMessageRepository.findBySessionIdOrderByCreatedAtAscIdAsc(sessionId))
                .thenReturn(List.of());
        Mockito.when(mlServiceClient.answer(Mockito.any(ChatRequest.class)))
                .thenReturn(new MlServiceResponse("Ответ", "ANSWER", List.of("23-solar.md"), 0.8, 120L, null));

        ChatResponse response = chatService.sendMessage(sessionId, "Можно ли поставить панели на фасад?");

        assertEquals("Ответ", response.text());
        assertEquals("ANSWER", response.action());
        assertEquals(120L, response.latencyMs());
        Mockito.verify(chatMessageRepository, Mockito.times(2)).save(Mockito.any(ChatMessage.class));
    }

    @Test
    @DisplayName("сообщение - пустой вопрос, ошибка")
    void sendMessage_EmptyQuestion_ThrowsException() {
        UUID sessionId = UUID.randomUUID();

        assertThrows(IllegalArgumentException.class, () -> chatService.sendMessage(sessionId, " "));
    }

    @Test
    @DisplayName("сообщение - сессия не найдена, ошибка")
    void sendMessage_SessionNotFound_ThrowsException() {
        UUID sessionId = UUID.randomUUID();

        Mockito.when(dialogSessionRepository.findById(sessionId)).thenReturn(Optional.empty());

        assertThrows(NoSuchElementException.class, () -> chatService.sendMessage(sessionId, "Вопрос"));
    }

    @Test
    @DisplayName("сообщение - ml-service упал, возвращается безопасный ответ")
    void sendMessage_MlServiceFails_ReturnsErrorResponse() {
        UUID sessionId = UUID.randomUUID();
        DialogSession session = new DialogSession(sessionId, Instant.now(), false);

        Mockito.when(dialogSessionRepository.findById(sessionId)).thenReturn(Optional.of(session));
        Mockito.when(chatMessageRepository.findBySessionIdOrderByCreatedAtAscIdAsc(sessionId))
                .thenReturn(List.of());
        Mockito.when(mlServiceClient.answer(Mockito.any(ChatRequest.class)))
                .thenThrow(new NotReadyException("MlServiceClient.answer", "Ваня", "3.2"));

        ChatResponse response = chatService.sendMessage(sessionId, "Вопрос");

        assertEquals("ERROR", response.action());
        assertNotNull(response.text());
        Mockito.verify(chatMessageRepository, Mockito.times(2)).save(Mockito.any(ChatMessage.class));
    }

    @Test
    @DisplayName("история - сессия не найдена, ошибка")
    void history_SessionNotFound_ThrowsException() {
        UUID sessionId = UUID.randomUUID();

        Mockito.when(dialogSessionRepository.findById(sessionId)).thenReturn(Optional.empty());

        assertThrows(NoSuchElementException.class, () -> chatService.history(sessionId));
    }

    @Test
    @DisplayName("список сессий - считает сообщения и заявки")
    void findAllSessions_ReturnsSessionsWithMessageCount() {
        UUID sessionId = UUID.randomUUID();
        DialogSession session = new DialogSession(sessionId, Instant.now(), true);

        Mockito.when(dialogSessionRepository.findAllByOrderByCreatedAtDesc()).thenReturn(List.of(session));
        Mockito.when(chatMessageRepository.countBySessionId(sessionId)).thenReturn(4L);

        List<SessionDto> sessions = chatService.findAllSessions();

        assertEquals(1, sessions.size());
        assertEquals(4L, sessions.get(0).messageCount());
        assertTrue(sessions.get(0).leadSubmitted());
    }
}
