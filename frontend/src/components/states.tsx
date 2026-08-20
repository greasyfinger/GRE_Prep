/**
 * Shared, accessible representations of loading / empty / error / offline /
 * backend-unavailable states. Built from React Spectrum primitives so the app
 * has a single vocabulary for these conditions (no ad-hoc design system).
 */
import { type ReactNode } from 'react';
import {
  Button,
  Content,
  Flex,
  Heading,
  IllustratedMessage,
  ProgressCircle,
  Text,
} from '@adobe/react-spectrum';

export function LoadingState({ label = 'Loading' }: { label?: string }) {
  return (
    <Flex alignItems="center" justifyContent="center" height="size-2000" data-testid="loading-state">
      <ProgressCircle aria-label={label} isIndeterminate />
    </Flex>
  );
}

export function EmptyState({
  title,
  description,
  children,
}: {
  title: string;
  description?: string;
  children?: ReactNode;
}) {
  return (
    <IllustratedMessage data-testid="empty-state">
      <Heading>{title}</Heading>
      {description ? <Content>{description}</Content> : null}
      {children}
    </IllustratedMessage>
  );
}

export function ErrorState({
  title = 'Something went wrong',
  description,
  onRetry,
}: {
  title?: string;
  description?: string;
  onRetry?: () => void;
}) {
  return (
    <Flex
      direction="column"
      alignItems="center"
      gap="size-150"
      marginY="size-400"
      data-testid="error-state"
    >
      <Heading level={3}>{title}</Heading>
      {description ? <Text>{description}</Text> : null}
      {onRetry ? (
        <Button variant="primary" onPress={onRetry}>
          Try again
        </Button>
      ) : null}
    </Flex>
  );
}

export function BackendUnavailable({ onRetry }: { onRetry?: () => void }) {
  return (
    <Flex
      direction="column"
      alignItems="center"
      gap="size-150"
      marginY="size-400"
      data-testid="backend-unavailable"
    >
      <Heading level={3}>Backend unavailable</Heading>
      <Text>
        The app can’t reach the local backend service. Start it and try again — your study
        data is safe.
      </Text>
      {onRetry ? (
        <Button variant="primary" onPress={onRetry}>
          Retry
        </Button>
      ) : null}
    </Flex>
  );
}
