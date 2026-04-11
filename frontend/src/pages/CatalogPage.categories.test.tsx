import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';
import CatalogPage from './CatalogPage';

const categoriesMock = [
  { id: 1, name: 'Root A', parent_id: undefined, level: 0, created_at: new Date().toISOString() },
  { id: 2, name: 'Child A1', parent_id: 1, level: 1, created_at: new Date().toISOString() },
  { id: 3, name: 'Grandchild A1', parent_id: 2, level: 2, created_at: new Date().toISOString() },
  { id: 4, name: 'Root B', parent_id: undefined, level: 0, created_at: new Date().toISOString() },
];

vi.mock('../hooks/usePricing', () => ({
  useCategories: () => ({
    categories: categoriesMock,
    refetch: vi.fn(),
  }),
  usePricingItems: () => ({
    items: [],
    loading: false,
    refetch: vi.fn(),
  }),
}));

vi.mock('../services/pricing.service', () => ({
  pricingService: {
    createPricingItem: vi.fn(),
    updatePricingItem: vi.fn(),
    deletePricingItem: vi.fn(),
    importPricingItems: vi.fn(),
    exportPricingItems: vi.fn(),
    createCategory: vi.fn(),
    updateCategory: vi.fn(),
    deleteCategory: vi.fn(),
  },
}));

describe('CatalogPage category hierarchy guard', () => {
  it('excludes descendants from parent selector when editing a category', async () => {
    render(<CatalogPage />);

    await userEvent.click(screen.getByRole('button', { name: /Manage/i }));

    const editButtons = screen.getAllByRole('button', { name: /^Edit$/i });
    await userEvent.click(editButtons[0]);

    const parentSelect = screen.getByRole('combobox') as HTMLSelectElement;
    const optionLabels = Array.from(parentSelect.options).map((option) => option.textContent || '');

    expect(optionLabels).toContain('None');
    expect(optionLabels).toContain('Root B');
    expect(optionLabels).not.toContain('Root A');
    expect(optionLabels).not.toContain('Child A1');
    expect(optionLabels).not.toContain('Grandchild A1');
  });
});
