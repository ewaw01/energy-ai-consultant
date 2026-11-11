package com.energy.consultant.entity;

import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.GeneratedValue;
import jakarta.persistence.GenerationType;
import jakarta.persistence.Id;
import jakarta.persistence.Table;
import lombok.AllArgsConstructor;
import lombok.Data;
import lombok.NoArgsConstructor;

import java.time.Instant;
import java.util.UUID;

@Entity
@Table(name = "chat_messages")
@NoArgsConstructor
@AllArgsConstructor
@Data
public class ChatMessage {
    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    @Column(name = "id")
    private Long id;

    @Column(name = "session_id")
    private UUID sessionId;

    @Column(name = "role")
    private String role;

    @Column(name = "content", length = 10000)
    private String content;

    @Column(name = "created_at")
    private Instant createdAt;

    @Column(name = "action")
    private String action;

    @Column(name = "sources", length = 4000)
    private String sources;

    @Column(name = "latency_ms")
    private Long latencyMs;

    @Column(name = "confidence")
    private Double confidence;
}
