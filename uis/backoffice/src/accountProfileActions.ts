import type { ProfileUpdatePayload } from './authTypes';

export interface EditableProfile {
  name: string;
  phone: string;
  address: string;
}

export type ProfileField = keyof EditableProfile;
export type ProfileErrors = Partial<Record<ProfileField, string>>;

export function validateProfile(values: EditableProfile): ProfileErrors {
  const errors: ProfileErrors = {};
  if (values.name.length > 0 && values.name.trim().length === 0) {
    errors.name = 'Name cannot contain only spaces.';
  }
  return errors;
}

export function toProfilePayload(values: EditableProfile): ProfileUpdatePayload {
  return {
    name: values.name.trim() || null,
    phone: values.phone.trim() || null,
    address: values.address.trim() || null,
  };
}

/** Translate the authApi's flattened FastAPI validation details to editable fields. */
export function profileFieldErrors(message: string): ProfileErrors {
  const errors: ProfileErrors = {};
  for (const part of message.split('. ')) {
    const match = part.match(/^(?:(?:body|query|path)\s*→\s*)?([\w.]+):\s*(.+)/i);
    const path = match?.[1].split('.');
    const field = path?.[path.length - 1];
    if ((field === 'name' || field === 'phone' || field === 'address') && match) {
      errors[field] = match[2];
    }
  }
  return errors;
}