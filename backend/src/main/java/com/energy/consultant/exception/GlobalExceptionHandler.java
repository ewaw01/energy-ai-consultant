package com.energy.consultant.exception;

import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.http.converter.HttpMessageNotReadableException;
import org.springframework.web.bind.MethodArgumentNotValidException;
import org.springframework.web.bind.annotation.ControllerAdvice;
import org.springframework.web.bind.annotation.ExceptionHandler;
import org.springframework.web.servlet.resource.NoResourceFoundException;

import java.time.LocalDateTime;
import java.util.NoSuchElementException;
import java.util.stream.Collectors;

@ControllerAdvice
public class GlobalExceptionHandler {
    private final Logger log = LoggerFactory.getLogger(this.getClass());

    @ExceptionHandler(Exception.class)
    public ResponseEntity<ErrorResponseDto> handleException(Exception e) {
        log.error("handleException:\n" + "Exception: " + e + "; Message: " + e.getMessage());

        return ResponseEntity.internalServerError().body(
                new ErrorResponseDto(
                        "Something went wrong",
                        e.getMessage(),
                        LocalDateTime.now()
                )
        );
    }

    @ExceptionHandler(NoSuchElementException.class)
    public ResponseEntity<ErrorResponseDto> handleNotFound(NoSuchElementException e) {
        log.error("NoSuchElementException: {}", e.getMessage());

        return ResponseEntity.status(HttpStatus.NOT_FOUND).body(
                new ErrorResponseDto(
                        "Not found",
                        e.getMessage(),
                        LocalDateTime.now()
                )
        );
    }

    @ExceptionHandler({
            IllegalArgumentException.class,
            IllegalStateException.class,
    })
    public ResponseEntity<ErrorResponseDto> handleBadRequest(Exception e) {
        log.error("Bad request: {}", e.getMessage());

        return ResponseEntity.badRequest().body(
                new ErrorResponseDto(
                        "Bad request",
                        e.getMessage(),
                        LocalDateTime.now()
                )
        );
    }

    @ExceptionHandler(MethodArgumentNotValidException.class)
    public ResponseEntity<ErrorResponseDto> handleValidation(MethodArgumentNotValidException e) {
        String details = e.getBindingResult().getFieldErrors().stream()
                .map(error -> error.getField() + ": " + error.getDefaultMessage())
                .collect(Collectors.joining("; "));
        log.error("Validation failed: {}", details);

        return ResponseEntity.badRequest().body(
                new ErrorResponseDto(
                        "Bad request",
                        details,
                        LocalDateTime.now()
                )
        );
    }

    @ExceptionHandler(HttpMessageNotReadableException.class)
    public ResponseEntity<ErrorResponseDto> handleUnreadable(HttpMessageNotReadableException e) {
        log.error("Malformed json: {}", e.getMessage());

        return ResponseEntity.badRequest().body(
                new ErrorResponseDto(
                        "Malformed json",
                        "Request body is not valid json",
                        LocalDateTime.now()
                )
        );
    }

    @ExceptionHandler(NotReadyException.class)
    public ResponseEntity<ErrorResponseDto> handleNotReady(NotReadyException e) {
        log.error("NotReadyException: {}", e.getMessage());

        return ResponseEntity.status(HttpStatus.SERVICE_UNAVAILABLE).body(
                new ErrorResponseDto(
                        "Service is not ready",
                        e.getMessage(),
                        LocalDateTime.now()
                )
        );
    }

    @ExceptionHandler(NoResourceFoundException.class)
    public ResponseEntity<ErrorResponseDto> handleNoResource(NoResourceFoundException e) {
        log.debug("No static resource: {}", e.getResourcePath());

        return ResponseEntity.status(HttpStatus.NOT_FOUND).body(
                new ErrorResponseDto(
                        "Not found",
                        "Resource not found: " + e.getResourcePath(),
                        LocalDateTime.now()
                )
        );
    }

    @ExceptionHandler(LeadAlreadyExistsException.class)
    public ResponseEntity<ErrorResponseDto> handleLeadExists(LeadAlreadyExistsException e) {
        log.error("LeadAlreadyExistsException: {}", e.getMessage());

        return ResponseEntity.status(HttpStatus.CONFLICT).body(
                new ErrorResponseDto(
                        "Lead already exists",
                        e.getMessage(),
                        LocalDateTime.now()
                )
        );
    }
}
