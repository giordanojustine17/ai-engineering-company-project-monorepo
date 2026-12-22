import { registerAndLogin, RegistrationSignInError } from '../src/authFormActions';

const registration = { email: 'buyer@example.com', password: 'secret' };
const login = { email: 'buyer@example.com', password: 'secret' };

describe('registerAndLogin', () => {
  test('registers once and then signs in', async () => {
    // Arrange
    const api = { register: jest.fn().mockResolvedValue({}), login: jest.fn().mockResolvedValue({}) };

    // Act
    await registerAndLogin(registration, login, api);

    // Assert
    expect(api.register).toHaveBeenCalledTimes(1);
    expect(api.login).toHaveBeenCalledTimes(1);
  });

  test('wraps a post-registration login failure and never retries registration', async () => {
    // Arrange
    const api = { register: jest.fn().mockResolvedValue({}), login: jest.fn().mockRejectedValue(new Error('private backend detail')) };

    // Act
    const result = registerAndLogin(registration, login, api);

    // Assert
    await expect(result).rejects.toBeInstanceOf(RegistrationSignInError);
    expect(api.register).toHaveBeenCalledTimes(1);
    expect(api.login).toHaveBeenCalledTimes(1);
  });

  test('propagates registration failure without attempting login', async () => {
    // Arrange
    const api = { register: jest.fn().mockRejectedValue(new Error('already exists')), login: jest.fn() };

    // Act / Assert
    await expect(registerAndLogin(registration, login, api)).rejects.toThrow('already exists');
    expect(api.login).not.toHaveBeenCalled();
  });
});