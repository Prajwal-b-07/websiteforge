import Cookies from 'js-cookie';

const TOKEN_KEY = 'wf_token';
const TOKEN_EXPIRY_DAYS = 7;

export function setToken(token: string): void {
  Cookies.set(TOKEN_KEY, token, {
    expires: TOKEN_EXPIRY_DAYS,
    secure: process.env.NODE_ENV === 'production',
    sameSite: 'strict',
  });
}

export function getToken(): string | undefined {
  return Cookies.get(TOKEN_KEY);
}

export function removeToken(): void {
  Cookies.remove(TOKEN_KEY);
}

export function isAuthenticated(): boolean {
  const token = getToken();
  return !!token;
}
