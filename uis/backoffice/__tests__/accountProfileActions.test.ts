import {
  profileFieldErrors,
  toProfilePayload,
  validateProfile,
  type EditableProfile,
} from '../src/accountProfileActions';

describe('account profile actions', () => {
  test('accepts valid names and reports names containing only whitespace', () => {
    expect(validateProfile({ name: 'Lucía', phone: '555-0100', address: 'Main St' })).toEqual({});
    expect(validateProfile({ name: '   ', phone: '', address: '' })).toEqual({
      name: 'Name cannot contain only spaces.',
    });
    expect(validateProfile({ name: '', phone: '', address: '' })).toEqual({});
  });

  test('trims profile fields and maps blank values to null in the API payload', () => {
    const values: EditableProfile = {
      name: '  Lucía  ',
      phone: ' 555-0100 ',
      address: '   ',
    };

    expect(toProfilePayload(values)).toEqual({
      name: 'Lucía',
      phone: '555-0100',
      address: null,
    });
  });

  test('maps allowed profile field errors and ignores unrelated backend details', () => {
    expect(profileFieldErrors('body → name: Required. query.phone: Invalid. role: Forbidden')).toEqual({
      name: 'Required',
      phone: 'Invalid',
    });
    expect(profileFieldErrors('internal_secret: do not expose')).toEqual({});
  });
});