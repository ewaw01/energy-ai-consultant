package com.energy.consultant.service;

import com.energy.consultant.dto.LeadDto;
import com.energy.consultant.dto.LeadResponseDto;
import com.energy.consultant.entity.DialogSession;
import com.energy.consultant.entity.Lead;
import com.energy.consultant.exception.LeadAlreadyExistsException;
import com.energy.consultant.repository.DialogSessionRepository;
import com.energy.consultant.repository.LeadRepository;
import lombok.RequiredArgsConstructor;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.time.Instant;
import java.util.List;
import java.util.NoSuchElementException;
import java.util.UUID;

@Service
@RequiredArgsConstructor
public class LeadService {
    private final Logger log = LoggerFactory.getLogger(LeadService.class);
    private final LeadRepository leadRepository;
    private final DialogSessionRepository dialogSessionRepository;

    @Transactional
    public void saveLead(UUID sessionId, LeadDto leadDto) {
        log.info("called method saveLead");

        DialogSession session = dialogSessionRepository.findById(sessionId).orElseThrow(
                () -> new NoSuchElementException("Session with id " + sessionId + " not found")
        );

        if (leadRepository.existsBySessionId(sessionId)) {
            throw new LeadAlreadyExistsException("Lead for session " + sessionId + " already exists");
        }

        Lead lead = new Lead(
                null,
                sessionId,
                leadDto.name(),
                leadDto.phone(),
                leadDto.company(),
                leadDto.summary(),
                Instant.now()
        );
        leadRepository.save(lead);

        session.setLeadSubmitted(true);
        dialogSessionRepository.save(session);
    }

    @Transactional(readOnly = true)
    public List<LeadResponseDto> findAllLeads() {
        log.info("called method findAllLeads");

        return leadRepository.findAllByOrderByCreatedAtDesc()
                .stream()
                .map(lead -> new LeadResponseDto(
                        lead.getId(),
                        lead.getSessionId(),
                        lead.getName(),
                        lead.getPhone(),
                        lead.getCompany(),
                        lead.getSummary(),
                        lead.getCreatedAt()
                ))
                .toList();
    }
}
