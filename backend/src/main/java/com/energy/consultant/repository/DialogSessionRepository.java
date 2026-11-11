package com.energy.consultant.repository;

import com.energy.consultant.entity.DialogSession;
import org.springframework.data.jpa.repository.JpaRepository;

import java.util.List;
import java.util.UUID;

public interface DialogSessionRepository extends JpaRepository<DialogSession, UUID> {
    List<DialogSession> findAllByOrderByCreatedAtDesc();
}
