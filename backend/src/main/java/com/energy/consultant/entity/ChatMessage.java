package com.energy.consultant.entity;

import jakarta.persistence.Entity;
import jakarta.persistence.GeneratedValue;
import jakarta.persistence.GenerationType;
import jakarta.persistence.Id;
import jakarta.persistence.Table;
import java.time.Instant;
import java.util.UUID;

/**
 * Одна реплика диалога (role: "user" | "assistant"). Владелец — Вадим (задача 3.2).
 * Для ответов ассистента сохраняем action/sources/latency — нужно для
 * режима отладки и разбора качества после хакатона.
 */
@Entity
@Table(name = "chat_messages")
public class ChatMessage {

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    private UUID sessionId;

    private String role;

    private String content;

    private Instant createdAt;

    protected ChatMessage() {
        // для JPA
    }

    public Long getId() {
        return id;
    }

    public UUID getSessionId() {
        return sessionId;
    }

    public String getRole() {
        return role;
    }

    public String getContent() {
        return content;
    }

    public Instant getCreatedAt() {
        return createdAt;
    }
}
