// Client-side validation for instant feedback. Mirrors app/validation.py;
// the server re-validates everything and is the source of truth.

const EMAIL_RE = /^[^@\s]+@[^@\s]+\.[^@\s]{2,}$/;
const PHONE_RE = /^\+?[0-9][0-9\s().-]{5,18}[0-9]$/;

export function validateLead(v, { sources, statuses }) {
  const errors = {};
  if (!v.name.trim()) errors.name = "This field is required.";
  else if (v.name.trim().length > 100) errors.name = "Must be at most 100 characters.";

  if (!v.email.trim()) errors.email = "This field is required.";
  else if (!EMAIL_RE.test(v.email.trim())) errors.email = "Enter a valid email address.";

  if (v.phone.trim() && !PHONE_RE.test(v.phone.trim())) {
    errors.phone = "Enter a valid phone number (digits, spaces, + ( ) - . allowed).";
  }
  if (v.company.trim().length > 100) errors.company = "Must be at most 100 characters.";
  if (!sources.includes(v.source)) errors.source = "Choose a source.";
  if (!statuses.includes(v.status)) errors.status = "Choose a status.";
  return errors;
}

export function validateCredentials({ email, password }) {
  const errors = {};
  if (!EMAIL_RE.test(email.trim())) errors.email = "Enter a valid email address.";
  if (password.length < 8) errors.password = "Password must be at least 8 characters.";
  return errors;
}
