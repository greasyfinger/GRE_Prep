import { describe, expect, it } from 'vitest';
import { screen } from '@testing-library/react';
import { renderWithProviders } from '../test/renderWithProviders';
import { SectionCard, PageLayout } from './Card';

describe('SectionCard', () => {
  it('renders children', () => {
    renderWithProviders(<SectionCard>Hello card</SectionCard>);
    expect(screen.getByText('Hello card')).toBeInTheDocument();
  });

  it('elevated variant renders children too', () => {
    renderWithProviders(<SectionCard elevated>Elevated card</SectionCard>);
    expect(screen.getByText('Elevated card')).toBeInTheDocument();
  });

  it('forwards extra props like data-testid', () => {
    renderWithProviders(<SectionCard data-testid="my-card">Content</SectionCard>);
    expect(screen.getByTestId('my-card')).toBeInTheDocument();
  });
});

describe('PageLayout', () => {
  it('renders children', () => {
    renderWithProviders(<PageLayout><p>Layout child</p></PageLayout>);
    expect(screen.getByText('Layout child')).toBeInTheDocument();
  });
});
