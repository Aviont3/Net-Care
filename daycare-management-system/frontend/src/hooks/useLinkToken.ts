import { useEffect, useState } from 'react';
import { useLocation } from 'react-router-dom';

/**
 * The secret after # in an account link. It is taken out of the address bar
 * at once so it doesn't stay in the browser history of a shared tablet.
 */
export function useLinkToken(): string {
  const { hash } = useLocation();
  const [token, setToken] = useState(hash.slice(1));
  useEffect(() => {
    if (!hash) return;
    setToken(hash.slice(1));
    window.history.replaceState(window.history.state, '', window.location.pathname);
  }, [hash]);
  return token;
}
