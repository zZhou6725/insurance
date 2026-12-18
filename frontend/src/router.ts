import { useEffect, useState } from 'react';

export interface AppLocation {
  pathname: string;
  search: string;
}

function currentLocation(): AppLocation {
  return {
    pathname: window.location.pathname,
    search: window.location.search,
  };
}

export function navigate(to: string): void {
  window.history.pushState({}, '', to);
  window.dispatchEvent(new PopStateEvent('popstate'));
  window.scrollTo({ top: 0, behavior: 'auto' });
}

export function useAppLocation(): AppLocation {
  const [location, setLocation] = useState<AppLocation>(currentLocation);

  useEffect(() => {
    const sync = () => setLocation(currentLocation());
    window.addEventListener('popstate', sync);
    return () => window.removeEventListener('popstate', sync);
  }, []);

  return location;
}

export function useRouteParam(pattern: RegExp): string | null {
  const { pathname } = useAppLocation();
  const match = pattern.exec(pathname);
  return match?.[1] ?? null;
}
