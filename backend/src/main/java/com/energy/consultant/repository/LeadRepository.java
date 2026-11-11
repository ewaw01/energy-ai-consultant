package com.energy.consultant.repository;

import com.energy.consultant.entity.Lead;
import org.springframework.data.jpa.repository.JpaRepository;

import java.util.List;
import java.util.UUID;

public interface LeadRepository extends JpaRepository<Lead, Long> {
    List<Lead> findAllByOrderByCreatedAtDesc();

    boolean existsBySessionId(UUID sessionId);
}
