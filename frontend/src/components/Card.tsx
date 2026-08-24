/**
 * Shared card / section-card primitives so every page uses the same
 * visual surface.  Built from React Spectrum tokens — no ad-hoc design
 * system, no heavy custom CSS.
 *
 * Usage:
 *   <SectionCard>           — default surface card (gray-100 bg, thin border, medium radius)
 *   <SectionCard elevated>  — slightly lifted (gray-200 bg + blue-400 border accent)
 *
 * Both accept a subset of layout props (marginTop, maxWidth, data-testid, etc.)
 * for composition without per-page ad-hoc styling.
 */
import { type ReactNode } from 'react';
import { Flex, View } from '@adobe/react-spectrum';

interface SectionCardProps {
  children: ReactNode;
  /** Elevated variant: slightly darker background + accent border */
  elevated?: boolean;
  /** Forward any extra View-like props (margin, width, etc.) */
  [key: string]: unknown;
}

export function SectionCard({ children, elevated = false, ...rest }: SectionCardProps) {
  // We extract known View style-token props from rest and pass them
  // as individual named attributes so TypeScript stays happy.
  return (
    <View
      backgroundColor={elevated ? 'gray-200' : 'gray-100'}
      borderWidth="thin"
      borderColor={elevated ? 'blue-400' : 'gray-300'}
      borderRadius="medium"
      padding="size-300"
      {...rest}
    >
      {children}
    </View>
  );
}

/**
 * PageLayout — wraps the page in a constrained column with consistent
 * vertical rhythm.  Applied inside every page root so the max-width and
 * gap are uniform.
 */
export function PageLayout({ children }: { children: ReactNode }) {
  return (
    <Flex direction="column" gap="size-300" maxWidth="size-6000" marginX="auto">
      {children}
    </Flex>
  );
}
