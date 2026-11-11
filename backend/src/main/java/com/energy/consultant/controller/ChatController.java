package com.energy.consultant.controller;

import com.energy.consultant.dto.ChatResponse;
import com.energy.consultant.dto.LeadDto;
import com.energy.consultant.dto.MessageDto;
import com.energy.consultant.service.ChatService;
import java.util.List;
import java.util.Map;
import java.util.UUID;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

/**
 * HTTP API чата для фронтенда. Владелец — Вадим (задача 3.2).
 * Детальный контракт фиксируется в docs/api.txt (черновик — contracts.md §3).
 */
@RestController
@RequestMapping("/api")
public class ChatController {

    private final ChatService chatService;

    public ChatController(ChatService chatService) {
        this.chatService = chatService;
    }

    /** Создать сессию диалога. Ответ: {"sessionId": "..."}. */
    @PostMapping("/sessions")
    public Map<String, UUID> createSession() {
        return Map.of("sessionId", chatService.newSession());
    }

    /** Сообщение пользователя. Тело: {"question": "..."}. Ответ — ChatResponse. */
    @PostMapping("/sessions/{id}/messages")
    public ChatResponse sendMessage(@PathVariable UUID id, @RequestBody Map<String, String> body) {
        return chatService.sendMessage(id, body.get("question"));
    }

    /** История сессии (восстановление чата после перезагрузки страницы). */
    @GetMapping("/sessions/{id}")
    public List<MessageDto> history(@PathVariable UUID id) {
        return chatService.history(id);
    }

    /** Заявка менеджеру. Тело — LeadDto. */
    @PostMapping("/sessions/{id}/lead")
    public void saveLead(@PathVariable UUID id, @RequestBody LeadDto lead) {
        chatService.saveLead(id, lead);
    }
}
