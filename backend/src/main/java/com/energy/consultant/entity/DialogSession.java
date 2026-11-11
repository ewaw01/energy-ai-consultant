package com.energy.consultant.entity;

import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.Id;
import jakarta.persistence.Table;
import lombok.AllArgsConstructor;
import lombok.Data;
import lombok.NoArgsConstructor;

import java.time.Instant;
import java.util.UUID;

@Entity
@Table(name = "dialog_sessions")
@NoArgsConstructor
@AllArgsConstructor
@Data
public class DialogSession {
    @Id
    @Column(name = "id")
    private UUID id;

    @Column(name = "created_at")
    private Instant createdAt;

    @Column(name = "lead_submitted")
    private boolean leadSubmitted;
}
