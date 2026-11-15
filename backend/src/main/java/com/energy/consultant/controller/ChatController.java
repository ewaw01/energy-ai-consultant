package com.energy.consultant.controller;

import com.energy.consultant.dto.ChatResponse;
import com.energy.consultant.dto.HistoryMessageDto;
import com.energy.consultant.dto.LeadDto;
import com.energy.consultant.dto.QuestionRequest;
import com.energy.consultant.service.ChatService;
import com.energy.consultant.service.LeadService;
import jakarta.validation.Valid;
import lombok.RequiredArgsConstructor;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.*;
import org.springframework.web.servlet.mvc.method.annotation.SseEmitter;

import java.util.List;
import java.util.Map;
import java.util.UUID;

@RestController
@RequiredArgsConstructor
@RequestMapping("/api")
public class ChatController {
    private final Logger log = LoggerFactory.getLogger(ChatController.class);
    private final ChatService chatService;
    private final LeadService leadService;

    @PostMapping("/sessions")
    public ResponseEntity<Map<String, UUID>> createSession() {
        log.info("called method createSession");

        return ResponseEntity.status(HttpStatus.CREATED)
                .body(Map.of("sessionId", chatService.newSession()));
    }

    @PostMapping("/sessions/{id}/messages")
    public ResponseEntity<ChatResponse> sendMessage(
            @PathVariable UUID id,
            @RequestBody @Valid QuestionRequest request
    ) {
        log.info("called method sendMessage");

        return ResponseEntity.ok().body(chatService.sendMessage(id, request.question()));
    }

    /**
     * Потоковый вариант sendMessage (SSE, контракт §3.1): браузер получает
     * события meta -> chunk* -> done | error и рисует ответ по мере генерации.
     */
    @PostMapping("/sessions/{id}/messages/stream")
    public SseEmitter sendMessageStream(
            @PathVariable UUID id,
            @RequestBody @Valid QuestionRequest request
    ) {
        log.info("called method sendMessageStream");

        return chatService.sendMessageStream(id, request.question());
    }

    @GetMapping("/sessions/{id}")
    public ResponseEntity<List<HistoryMessageDto>> history(@PathVariable UUID id) {
        log.info("called method history");

        return ResponseEntity.ok().body(chatService.history(id));
    }

    @PostMapping("/sessions/{id}/lead")
    public ResponseEntity<Map<String, String>> saveLead(
            @PathVariable UUID id,
            @RequestBody @Valid LeadDto lead
    ) {
        log.info("called method saveLead");

        leadService.saveLead(id, lead);
        return ResponseEntity.status(HttpStatus.CREATED).body(Map.of("status", "saved"));
    }
}
