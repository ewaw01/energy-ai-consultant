package com.energy.consultant.exception;

public class LeadAlreadyExistsException extends RuntimeException {

    public LeadAlreadyExistsException(String message) {
        super(message);
    }
}
