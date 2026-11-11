package com.energy.consultant.controller;

import com.energy.consultant.dto.LeadResponseDto;
import com.energy.consultant.dto.SessionDto;
import com.energy.consultant.service.ChatService;
import com.energy.consultant.service.LeadService;
import lombok.RequiredArgsConstructor;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

import java.util.List;

@RestController
@RequiredArgsConstructor
@RequestMapping("/api")
public class ManagerController {
    private final Logger log = LoggerFactory.getLogger(ManagerController.class);
    private final ChatService chatService;
    private final LeadService leadService;

    @GetMapping("/leads")
    public ResponseEntity<List<LeadResponseDto>> findAllLeads() {
        log.info("called method findAllLeads");

        return ResponseEntity.ok().body(leadService.findAllLeads());
    }

    @GetMapping("/sessions")
    public ResponseEntity<List<SessionDto>> findAllSessions() {
        log.info("called method findAllSessions");

        return ResponseEntity.ok().body(chatService.findAllSessions());
    }
}
