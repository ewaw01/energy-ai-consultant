package com.energy.consultant.exception;

/**
 * Маркер «модуль ещё не реализован» — аналог not_ready() из Python-ядра.
 * Когда владелец реализует метод, выброс этого исключения убирается.
 */
public class NotReadyException extends UnsupportedOperationException {

    public NotReadyException(String what, String owner, String task) {
        super(what + ": не реализовано — " + owner + ", задача " + task + " (docs/plan.md)");
    }
}
