import { useEffect } from 'react';
import useSystemStore from '../store/useSystemStore';

/** Apply the chosen theme and mode to the page, and the theme to the native title bar. */
export function useTheme() {
  const theme = useSystemStore((state) => state.theme);
  const setTheme = useSystemStore((state) => state.setTheme);
  const mode = useSystemStore((state) => state.mode);

  useEffect(() => {
    document.documentElement.dataset.mode = mode;
  }, [mode]);

  useEffect(() => {
    const light = window.matchMedia('(prefers-color-scheme: light)');
    const apply = () => {
      const active = theme === 'system' ? (light.matches ? 'light' : 'dark') : theme;
      document.documentElement.dataset.theme = active;
      window.pywebview?.api?.set_theme?.(active);
    };
    apply();
    light.addEventListener('change', apply);
    window.addEventListener('pywebviewready', apply); // the bridge can arrive after the page
    return () => {
      light.removeEventListener('change', apply);
      window.removeEventListener('pywebviewready', apply);
    };
  }, [theme]);

  return { theme, setTheme };
}
