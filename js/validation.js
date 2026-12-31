/**
 * ==========================================================================
 * STUDENT MANAGEMENT SYSTEM - VALIDATION LIBRARY (validation.js)
 * ==========================================================================
 */

function isEmpty(value) {
    return !value || value.trim().length === 0;
}

function isNumeric(value) {
    return /^\d+$/.test(value);
}

function isValidEmail(value) {
    if (isEmpty(value)) return false;
    const emailRegex = /^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$/;
    return emailRegex.test(value.trim());
}

function isValidRollNumber(value) {
    if (isEmpty(value)) return false;
    if (!isNumeric(value)) return false;
    const num = parseInt(value, 10);
    return num > 0;
}

function isValidPhoneNumber(value) {
    if (isEmpty(value)) return false;
    if (!isNumeric(value)) return false;
    return value.trim().length === 10;
}

function showError(inputEl, message) {
    if (!inputEl) return;
    inputEl.classList.add('is-invalid');
    const feedbackEl = inputEl.nextElementSibling;
    if (feedbackEl && feedbackEl.classList.contains('invalid-feedback')) {
        feedbackEl.textContent = message;
    }
}

function clearError(inputEl) {
    if (!inputEl) return;
    inputEl.classList.remove('is-invalid');
}

function validateFormInputs(formEl) {
    let isValid = true;
    const inputs = formEl.querySelectorAll('input, select, textarea');

    inputs.forEach(input => {
        if (input.disabled) return;
        clearError(input);

        if (input.hasAttribute('required') && isEmpty(input.value)) {
            showError(input, `${input.placeholder || 'This field'} is required.`);
            isValid = false;
            return;
        }

        if (input.type === 'email') {
            if (!isEmpty(input.value) && !isValidEmail(input.value)) {
                showError(input, 'Please enter a valid email address (e.g. name@gmail.com).');
                isValid = false;
            }
        }

        if (input.type === 'password' && !isEmpty(input.value)) {
            if (input.value.length < 6) {
                showError(input, 'Password must be at least 6 characters.');
                isValid = false;
            }
        }

        if (input.id === 'roll' && !isEmpty(input.value)) {
            if (!isValidRollNumber(input.value)) {
                showError(input, 'Please enter a valid positive roll number.');
                isValid = false;
            }
        }

        if (input.id === 'phone' && !isEmpty(input.value)) {
            if (!isValidPhoneNumber(input.value)) {
                showError(input, 'Please enter a valid 10-digit phone number.');
                isValid = false;
            }
        }
    });

    return isValid;
}
