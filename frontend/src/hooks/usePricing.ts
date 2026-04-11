import { useState, useEffect } from 'react';
import { pricingService } from '../services/pricing.service';
import type { PricingCategory, PricingItem } from '../types';

export function useCategories(parentId?: number) {
  const [categories, setCategories] = useState<PricingCategory[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const fetchCategories = async () => {
    try {
      setLoading(true);
      const data = await pricingService.getCategories(parentId);
      setCategories(data);
      setError(null);
    } catch (err) {
      setError('Failed to fetch categories');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchCategories();
  }, [parentId]);

  return { categories, loading, error, refetch: fetchCategories };
}

export function usePricingItems(categoryId?: number, costType?: string) {
  const [items, setItems] = useState<PricingItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const fetchItems = async () => {
    try {
      setLoading(true);
      const data = await pricingService.getPricingItems(categoryId, costType);
      setItems(data);
      setError(null);
    } catch (err) {
      setError('Failed to fetch pricing items');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchItems();
  }, [categoryId, costType]);

  return { items, loading, error, refetch: fetchItems };
}
