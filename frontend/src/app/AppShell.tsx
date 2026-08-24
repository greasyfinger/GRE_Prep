/**
 * Responsive application shell: a header with the app title, a live backend
 * status indicator, primary navigation, and a light/dark theme toggle.
 * Navigation adapts between a horizontal bar (desktop) and a compact wrap
 * (mobile) using Spectrum's responsive style props.
 */
import { type ReactNode } from 'react';
import { useQuery } from '@tanstack/react-query';
import {
  Flex,
  Header,
  Heading,
  StatusLight,
  View,
} from '@adobe/react-spectrum';
import { NavLink } from 'react-router-dom';
import { fetchVersion } from '../api/system';
import { useTheme } from './theme';

const NAV_ITEMS: { to: string; label: string }[] = [
  { to: '/', label: 'Dashboard' },
  { to: '/learn', label: 'Learn' },
  { to: '/practice', label: 'Practice' },
  { to: '/review', label: 'Review' },
  { to: '/backlog', label: 'Backlog' },
];

function BackendStatus() {
  const { isPending, isError } = useQuery({
    queryKey: ['version'],
    queryFn: ({ signal }) => fetchVersion(signal),
  });

  const variant = isError ? 'negative' : isPending ? 'neutral' : 'positive';
  const label = isError ? 'Backend offline' : isPending ? 'Connecting…' : 'Backend online';

  return (
    <StatusLight variant={variant} role="status" aria-label={label}>
      {label}
    </StatusLight>
  );
}

function ThemeToggle() {
  const { colorScheme, toggleColorScheme } = useTheme();
  const isDark = colorScheme === 'dark';
  return (
    <button
      type="button"
      data-testid="theme-toggle"
      onClick={toggleColorScheme}
      aria-label={isDark ? 'Switch to light mode' : 'Switch to dark mode'}
      title={isDark ? 'Switch to light mode' : 'Switch to dark mode'}
      style={{
        background: 'none',
        border: '1px solid var(--spectrum-global-color-gray-400, #b0b0b0)',
        borderRadius: 'var(--spectrum-alias-border-radius-regular, 4px)',
        cursor: 'pointer',
        padding: '4px 8px',
        fontSize: '1rem',
        lineHeight: 1,
        color: 'var(--spectrum-global-color-gray-800, #2c2c2c)',
        display: 'flex',
        alignItems: 'center',
        gap: '4px',
      }}
    >
      {isDark ? '☀️' : '🌙'}
    </button>
  );
}

export function AppShell({ children }: { children: ReactNode }) {
  return (
    <Flex direction="column" minHeight="100vh">
      <View
        elementType="header"
        backgroundColor="gray-50"
        borderBottomWidth="thin"
        borderBottomColor="gray-300"
        paddingX={{ base: 'size-200', M: 'size-400' }}
        paddingY="size-200"
      >
        <Header>
          <Flex
            direction={{ base: 'column', M: 'row' }}
            alignItems={{ base: 'start', M: 'center' }}
            justifyContent="space-between"
            gap="size-200"
          >
            <Heading level={1} margin={0} UNSAFE_style={{ fontSize: '1.25rem', letterSpacing: '-0.01em' }}>
              GRE Vocabulary Tutor
            </Heading>
            <Flex alignItems="center" gap="size-300" wrap width={{ base: '100%', M: 'auto' }}>
              <nav aria-label="Primary" style={{ maxWidth: '100%' }}>
                <ul
                  style={{
                    listStyle: 'none',
                    padding: 0,
                    margin: 0,
                    display: 'flex',
                    flexWrap: 'wrap',
                    maxWidth: '100%',
                    rowGap: 'var(--spectrum-global-dimension-size-100, 8px)',
                    columnGap: 'var(--spectrum-global-dimension-size-200, 16px)',
                  }}
                >
                  {NAV_ITEMS.map((item) => (
                    <li key={item.to}>
                      <NavLink
                        to={item.to}
                        end={item.to === '/'}
                        style={({ isActive }) => ({
                          textDecoration: 'none',
                          fontWeight: isActive ? 700 : 400,
                          color: isActive
                            ? 'var(--spectrum-global-color-blue-700)'
                            : 'var(--spectrum-global-color-gray-800)',
                          borderBottom: isActive
                            ? '2px solid var(--spectrum-global-color-blue-700)'
                            : '2px solid transparent',
                          paddingBottom: '2px',
                          transition: 'color 0.15s, border-color 0.15s',
                        })}
                      >
                        {item.label}
                      </NavLink>
                    </li>
                  ))}
                </ul>
              </nav>
              <ThemeToggle />
              <BackendStatus />
            </Flex>
          </Flex>
        </Header>
      </View>

      {/* box-sizing: border-box so horizontal padding stays inside the width
          rather than adding to it (which caused ~32px of horizontal overflow
          on a 390px mobile viewport). */}
      <View
        elementType="main"
        flex
        paddingX={{ base: 'size-200', M: 'size-400' }}
        paddingY="size-300"
        maxWidth="size-9000"
        width="100%"
        marginX="auto"
        UNSAFE_style={{ boxSizing: 'border-box' }}
      >
        {children}
      </View>
    </Flex>
  );
}
