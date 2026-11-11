package com.energy.consultant.entity;

import jakarta.persistence.Entity;
import jakarta.persistence.Id;
import jakarta.persistence.Table;
import java.time.Instant;
import java.util.UUID;

/**
 * Сессия диалога. Владелец — Вадим (задача 3.2).
 * Храним ВСЕ сессии, включая диалоги без заявки (требование кейса п.5).
 */
@Entity
@Table(name = "dialog_sessions")
public class DialogSession {

    @Id
    private UUID id;

    private Instant createdAt;

    /** true, если по сессии сохранена заявка менеджеру. */
    private boolean leadSubmitted;

    protected DialogSession() {
        // для JPA
    }

    public UUID getId() {
        return id;
    }

    public Instant getCreatedAt() {
        return createdAt;
    }

    public boolean isLeadSubmitted() {
        return leadSubmitted;
    }
}
