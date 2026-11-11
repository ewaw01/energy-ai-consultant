package com.energy.consultant.service;

import com.energy.consultant.dto.LeadDto;
import com.energy.consultant.dto.LeadResponseDto;
import com.energy.consultant.entity.DialogSession;
import com.energy.consultant.entity.Lead;
import com.energy.consultant.exception.LeadAlreadyExistsException;
import com.energy.consultant.repository.DialogSessionRepository;
import com.energy.consultant.repository.LeadRepository;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;
import org.mockito.InjectMocks;
import org.mockito.Mock;
import org.mockito.Mockito;
import org.mockito.junit.jupiter.MockitoExtension;

import java.time.Instant;
import java.util.List;
import java.util.NoSuchElementException;
import java.util.Optional;
import java.util.UUID;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

@ExtendWith(MockitoExtension.class)
class LeadServiceTest {

    @Mock
    private LeadRepository leadRepository;

    @Mock
    private DialogSessionRepository dialogSessionRepository;

    @InjectMocks
    private LeadService leadService;

    @Test
    @DisplayName("заявка - успешно, сессия помечается как с заявкой")
    void saveLead_Success() {
        UUID sessionId = UUID.randomUUID();
        DialogSession session = new DialogSession(sessionId, Instant.now(), false);
        LeadDto leadDto = new LeadDto("Иван Иванов", "+7 900 000-00-00", "ООО Ромашка", "Резюме диалога");

        Mockito.when(dialogSessionRepository.findById(sessionId)).thenReturn(Optional.of(session));

        leadService.saveLead(sessionId, leadDto);

        Mockito.verify(leadRepository, Mockito.times(1)).save(Mockito.any(Lead.class));
        Mockito.verify(dialogSessionRepository, Mockito.times(1)).save(session);
        assertTrue(session.isLeadSubmitted());
    }

    @Test
    @DisplayName("заявка - сессия не найдена, ошибка")
    void saveLead_SessionNotFound_ThrowsException() {
        UUID sessionId = UUID.randomUUID();
        LeadDto leadDto = new LeadDto("Иван Иванов", "+7 900 000-00-00", "ООО Ромашка", "Резюме диалога");

        Mockito.when(dialogSessionRepository.findById(sessionId)).thenReturn(Optional.empty());

        assertThrows(NoSuchElementException.class, () -> leadService.saveLead(sessionId, leadDto));
    }

    @Test
    @DisplayName("заявка - повторная отправка запрещена")
    void saveLead_AlreadyExists_ThrowsException() {
        UUID sessionId = UUID.randomUUID();
        DialogSession session = new DialogSession(sessionId, Instant.now(), true);
        LeadDto leadDto = new LeadDto("Иван Иванов", "+7 900 000-00-00", "ООО Ромашка", "Резюме диалога");

        Mockito.when(dialogSessionRepository.findById(sessionId)).thenReturn(Optional.of(session));
        Mockito.when(leadRepository.existsBySessionId(sessionId)).thenReturn(true);

        assertThrows(LeadAlreadyExistsException.class, () -> leadService.saveLead(sessionId, leadDto));
        Mockito.verify(leadRepository, Mockito.never()).save(Mockito.any(Lead.class));
    }

    @Test
    @DisplayName("список заявок - успешно")
    void findAllLeads_Success() {
        UUID sessionId = UUID.randomUUID();
        Lead lead = new Lead(
                1L,
                sessionId,
                "Иван Иванов",
                "+7 900 000-00-00",
                "ООО Ромашка",
                "Резюме диалога",
                Instant.now()
        );

        Mockito.when(leadRepository.findAllByOrderByCreatedAtDesc()).thenReturn(List.of(lead));

        List<LeadResponseDto> leads = leadService.findAllLeads();

        assertEquals(1, leads.size());
        assertEquals("Иван Иванов", leads.get(0).name());
        assertEquals(sessionId, leads.get(0).sessionId());
    }
}
