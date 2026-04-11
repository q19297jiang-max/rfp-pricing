import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';
import CatalogPage from './CatalogPage';
import { pricingService } from '../services/pricing.service';

const refetchMock = vi.fn();

vi.mock('../hooks/usePricing', () => ({
  useCategories: () => ({
    categories: [{ id: 1, name: 'Hardware' }],
  }),
  usePricingItems: () => ({
    items: [
      {
        id: 1,
        category_id: 1,
        sku: 'HW-001',
        name: 'Server A',
        price: 1000,
        currency: 'USD',
        cost_type: 'hardware',
        unit: 'unit',
        effective_date: new Date().toISOString(),
        is_active: true,
        created_at: new Date().toISOString(),
      },
    ],
    loading: false,
    refetch: refetchMock,
  }),
}));

vi.mock('../services/pricing.service', () => ({
  pricingService: {
    createPricingItem: vi.fn(),
    updatePricingItem: vi.fn(),
    deletePricingItem: vi.fn(),
    importPricingItems: vi.fn(),
    exportPricingItems: vi.fn(),
  },
}));

describe('CatalogPage', () => {
  it('creates a catalog item through modal', async () => {
    (pricingService.createPricingItem as any).mockResolvedValue({ id: 2 });

    render(<CatalogPage />);

    await userEvent.click(screen.getByRole('button', { name: /Add Item/i }));

    const textInputs = screen.getAllByRole('textbox');
    const nameInput = textInputs[0];
    const skuInput = textInputs[1];
    const priceInput = screen.getByRole('spinbutton');

    await userEvent.type(nameInput, 'Server B');
    await userEvent.type(skuInput, 'HW-002');
    await userEvent.clear(priceInput);
    await userEvent.type(priceInput, '2000');

    await userEvent.click(screen.getByRole('button', { name: /Create Item/i }));

    await waitFor(() => expect(pricingService.createPricingItem).toHaveBeenCalled());
  });

  it('imports catalog items from csv file', async () => {
    (pricingService.importPricingItems as any).mockResolvedValue({ created: 1, skipped: 0, errors: [] });

    render(<CatalogPage />);

    const fileInput = screen.getByLabelText(/Import catalog file/i) as HTMLInputElement;
    const file = new File(['name,price,category_id,cost_type\nServer C,3000,1,hardware'], 'catalog.csv', {
      type: 'text/csv',
    });

    await userEvent.upload(fileInput, file);

    await waitFor(() => expect(pricingService.importPricingItems).toHaveBeenCalledWith(file));
    expect(screen.getByText(/Import completed: 1 created, 0 skipped/i)).toBeInTheDocument();
  });

  it('edits an existing catalog item through modal', async () => {
    (pricingService.updatePricingItem as any).mockResolvedValue({ id: 1 });

    render(<CatalogPage />);

    await userEvent.click(screen.getByRole('button', { name: /^Edit$/i }));

    const nameInput = screen.getAllByRole('textbox')[0];
    await userEvent.clear(nameInput);
    await userEvent.type(nameInput, 'Server A Updated');

    await userEvent.click(screen.getByRole('button', { name: /Save Changes/i }));

    await waitFor(() => expect(pricingService.updatePricingItem).toHaveBeenCalled());
  });

  it('exports catalog items to excel', async () => {
    (pricingService.exportPricingItems as any).mockResolvedValue(new Blob(['xlsx']));
    const anchorClickMock = vi
      .spyOn(HTMLAnchorElement.prototype, 'click')
      .mockImplementation(() => {});

    const createObjectURLMock = vi.fn(() => 'blob:test-url');
    const revokeObjectURLMock = vi.fn();
    Object.defineProperty(window.URL, 'createObjectURL', {
      writable: true,
      value: createObjectURLMock,
    });
    Object.defineProperty(window.URL, 'revokeObjectURL', {
      writable: true,
      value: revokeObjectURLMock,
    });

    render(<CatalogPage />);

    await userEvent.click(screen.getByRole('button', { name: /Export Excel/i }));

    await waitFor(() =>
      expect(pricingService.exportPricingItems).toHaveBeenCalledWith({
        active_only: true,
        category_id: undefined,
        search: undefined,
      })
    );
    expect(createObjectURLMock).toHaveBeenCalled();
    expect(revokeObjectURLMock).toHaveBeenCalledWith('blob:test-url');

    anchorClickMock.mockRestore();
  });
});
