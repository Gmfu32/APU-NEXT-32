/**
 * Keeps the last data each Career Centre page loaded, so going back to a page
 * shows it at once while a fresh copy loads behind it. Memory only: it is gone
 * on reload, and signing out clears it.
 */
const store = new Map<string, unknown>();

export const getCachedPageData = <T,>(key: string): T | null => (store.has(key) ? (store.get(key) as T) : null);

export const setCachedPageData = <T,>(key: string, value: T): void => {
  store.set(key, value);
};

export const clearCachedPageData = (): void => {
  store.clear();
};

export const DASHBOARD_OVERVIEW_KEY = '/admin/dashboard/overview';
export const ADMIN_EMPLOYERS_KEY = '/admin/employers';
