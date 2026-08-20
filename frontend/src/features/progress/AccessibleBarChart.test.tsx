import { describe, expect, it } from 'vitest';
import { screen } from '@testing-library/react';
import { renderWithProviders } from '../../test/renderWithProviders';
import { AccessibleBarChart } from './AccessibleBarChart';

describe('AccessibleBarChart', () => {
  it('renders a text-alternative table with the same data', () => {
    renderWithProviders(
      <AccessibleBarChart
        title="Demo chart"
        testId="demo"
        valueLabel="Count"
        data={[
          { label: 'A', value: 3 },
          { label: 'B', value: 7 },
        ]}
      />,
    );
    const table = screen.getByTestId('demo-table');
    expect(table.tagName).toBe('TABLE');
    // Caption conveys the title; rows convey the values.
    expect(table).toHaveTextContent('Demo chart');
    expect(table).toHaveTextContent('A');
    expect(table).toHaveTextContent('3');
    expect(table).toHaveTextContent('B');
    expect(table).toHaveTextContent('7');
  });

  it('hides the decorative bars from assistive tech', () => {
    const { container } = renderWithProviders(
      <AccessibleBarChart title="Hidden bars" testId="h" data={[{ label: 'X', value: 1 }]} />,
    );
    const hidden = container.querySelector('[aria-hidden="true"]');
    expect(hidden).not.toBeNull();
  });

  it('shows a secondary column when provided', () => {
    renderWithProviders(
      <AccessibleBarChart
        title="Two series"
        testId="two"
        data={[{ label: 'A', value: 5, secondary: 2, secondaryLabel: 'Correct' }]}
      />,
    );
    const table = screen.getByTestId('two-table');
    expect(table).toHaveTextContent('Correct');
    expect(table).toHaveTextContent('2');
  });
});
