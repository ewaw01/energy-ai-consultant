package com.energy.consultant.repository;

import com.energy.consultant.entity.ChatMessage;
import org.springframework.data.jpa.repository.JpaRepository;

import java.util.List;
import java.util.UUID;

public interface ChatMessageRepository extends JpaRepository<ChatMessage, Long> {
    List<ChatMessage> findBySessionIdOrderByCreatedAtAscIdAsc(UUID sessionId);

    long countBySessionId(UUID sessionId);
}
