import { describe, expect, it, vi } from 'vitest';
import { screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { renderWithProviders } from '../test/renderWithProviders';
import { BackendUnavailable, EmptyState, ErrorState, LoadingState } from './states';

describe('shared state components', () => {
  it('loading state exposes an accessible label', () => {
    renderWithProviders(<LoadingState label="Loading dashboard" />);
    expect(screen.getByLabelText('Loading dashboard')).toBeInTheDocument();
  });

  it('empty state renders title and description', () => {
    renderWithProviders(<EmptyState title="Nothing due" description="You are all caught up." />);
    expect(screen.getByRole('heading', { name: 'Nothing due' })).toBeInTheDocument();
    expect(screen.getByText('You are all caught up.')).toBeInTheDocument();
  });

  it('error state retry button invokes the callback', async () => {
    const onRetry = vi.fn();
    renderWithProviders(<ErrorState description="Boom" onRetry={onRetry} />);
    await userEvent.click(screen.getByRole('button', { name: /try again/i }));
    expect(onRetry).toHaveBeenCalledOnce();
  });

  it('backend-unavailable state explains the offline condition and can retry', async () => {
    const onRetry = vi.fn();
    renderWithProviders(<BackendUnavailable onRetry={onRetry} />);
    expect(screen.getByRole('heading', { name: /backend unavailable/i })).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: /retry/i }));
    expect(onRetry).toHaveBeenCalledOnce();
  });
});
