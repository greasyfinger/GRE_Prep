import { describe, expect, it } from 'vitest';
import { screen } from '@testing-library/react';
import { renderWithProviders } from '../../test/renderWithProviders';
import { GroupGrid } from './GroupGrid';
import type { GroupCompletion } from '../../api/analytics';

const GROUPS: GroupCompletion[] = [
  { group_number: 1, total: 50, introduced: 30, done: 10, backlog: 0, introduced_fraction: 0.6 },
  { group_number: 2, total: 50, introduced: 10, done: 2, backlog: 1, introduced_fraction: 0.2 },
];

describe('GroupGrid', () => {
  it('renders a card per group', () => {
    renderWithProviders(<GroupGrid groups={GROUPS} />);
    expect(screen.getByTestId('group-card-1')).toBeInTheDocument();
    expect(screen.getByTestId('group-card-2')).toBeInTheDocument();
  });

  it('shows done and introduced labels for each group', () => {
    renderWithProviders(<GroupGrid groups={GROUPS} />);

    // Group 1: 10 done (20%), 30 introduced (60%)
    expect(screen.getByTestId('group-card-1-done-label')).toHaveTextContent('Done 10 (20%)');
    expect(screen.getByTestId('group-card-1-intro-label')).toHaveTextContent('Introduced 30 (60%)');

    // Group 2: 2 done (4%), 10 introduced (20%)
    expect(screen.getByTestId('group-card-2-done-label')).toHaveTextContent('Done 2 (4%)');
    expect(screen.getByTestId('group-card-2-intro-label')).toHaveTextContent('Introduced 10 (20%)');
  });

  it('renders an accessible table with group data', () => {
    renderWithProviders(<GroupGrid groups={GROUPS} />);
    const table = screen.getByTestId('group-grid-table');
    expect(table).toBeInTheDocument();
    // All groups are in the table
    expect(table).toHaveTextContent('Group 1');
    expect(table).toHaveTextContent('Group 2');
    // Key values present
    expect(table).toHaveTextContent('30'); // introduced for g1
    expect(table).toHaveTextContent('10'); // done for g1
    expect(table).toHaveTextContent('60%'); // introduced pct g1
    expect(table).toHaveTextContent('20%'); // done pct g1
  });

  it('shows empty state when no groups provided', () => {
    renderWithProviders(<GroupGrid groups={[]} />);
    expect(screen.getByTestId('group-grid-empty')).toBeInTheDocument();
  });

  it('handles a single group', () => {
    const single: GroupCompletion[] = [
      { group_number: 1, total: 100, introduced: 100, done: 100, backlog: 0, introduced_fraction: 1.0 },
    ];
    renderWithProviders(<GroupGrid groups={single} />);
    expect(screen.getByTestId('group-card-1-done-label')).toHaveTextContent('Done 100 (100%)');
    expect(screen.getByTestId('group-card-1-intro-label')).toHaveTextContent('Introduced 100 (100%)');
  });

  it('handles a group with total=0 gracefully', () => {
    const zeroed: GroupCompletion[] = [
      { group_number: 3, total: 0, introduced: 0, done: 0, backlog: 0, introduced_fraction: 0 },
    ];
    renderWithProviders(<GroupGrid groups={zeroed} />);
    expect(screen.getByTestId('group-card-3-done-label')).toHaveTextContent('Done 0 (0%)');
    expect(screen.getByTestId('group-card-3-intro-label')).toHaveTextContent('Introduced 0 (0%)');
  });
});
