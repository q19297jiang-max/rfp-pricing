import { useEffect, useMemo, useRef, useState, type ChangeEvent } from 'react';
import { useCategories, usePricingItems } from '../hooks/usePricing';
import { formatCurrency } from '../utils/format';
import type { PricingItemCreate } from '../types';
import { pricingService } from '../services/pricing.service';

export default function CatalogPage() {
  const { categories, refetch: refetchCategories } = useCategories();
  const { items, loading: itemsLoading, refetch } = usePricingItems();
  const [selectedCategory, setSelectedCategory] = useState<number | null>(null);
  const [showCreateModal, setShowCreateModal] = useState(false);
  const [showCategoryModal, setShowCategoryModal] = useState(false);
  const [editingItemId, setEditingItemId] = useState<number | null>(null);
  const [searchTerm, setSearchTerm] = useState('');
  const [saving, setSaving] = useState(false);
  const [categorySaving, setCategorySaving] = useState(false);
  const [editingCategoryId, setEditingCategoryId] = useState<number | null>(null);
  const [importing, setImporting] = useState(false);
  const [exporting, setExporting] = useState(false);
  const [collapsedCategoryIds, setCollapsedCategoryIds] = useState<Set<number>>(new Set());
  const [actionError, setActionError] = useState<string | null>(null);
  const [actionMessage, setActionMessage] = useState<string | null>(null);
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const [newItem, setNewItem] = useState<PricingItemCreate>({
    category_id: 0,
    sku: '',
    name: '',
    price: 0,
    currency: 'USD',
    cost_type: 'hardware',
  });
  const [categoryForm, setCategoryForm] = useState({
    name: '',
    description: '',
    parent_id: 0,
  });

  const filteredItems = selectedCategory
    ? items.filter((item) => item.category_id === selectedCategory)
    : items;

  const itemCountByCategory = items.reduce<Record<number, number>>((acc, item) => {
    acc[item.category_id] = (acc[item.category_id] || 0) + 1;
    return acc;
  }, {});

  const parentCategoryIds = new Set(
    categories
      .filter((category) => category.parent_id !== null && category.parent_id !== undefined)
      .map((category) => category.parent_id as number)
  );

  const leafCategories = categories.filter((category) => !parentCategoryIds.has(category.id));

  const categoryById = useMemo(() => {
    return new Map(categories.map((category) => [category.id, category]));
  }, [categories]);

  const categoryChildrenMap = useMemo(() => {
    const map = new Map<number | null, typeof categories>();
    for (const category of categories) {
      const parentId = category.parent_id ?? null;
      const existingChildren = map.get(parentId) || [];
      map.set(parentId, [...existingChildren, category]);
    }
    return map;
  }, [categories]);

  const rootCategories = categoryChildrenMap.get(null) || [];

  const getDescendantCategoryIds = (categoryId: number): Set<number> => {
    const descendants = new Set<number>();
    const queue = [categoryId];

    while (queue.length > 0) {
      const currentCategoryId = queue.shift();
      if (currentCategoryId === undefined) {
        continue;
      }

      const children = categoryChildrenMap.get(currentCategoryId) || [];
      for (const child of children) {
        if (!descendants.has(child.id)) {
          descendants.add(child.id);
          queue.push(child.id);
        }
      }
    }

    return descendants;
  };

  const invalidParentIdsForEditing = useMemo(() => {
    if (!editingCategoryId) {
      return new Set<number>();
    }
    const blockedIds = getDescendantCategoryIds(editingCategoryId);
    blockedIds.add(editingCategoryId);
    return blockedIds;
  }, [editingCategoryId, categoryChildrenMap]);

  useEffect(() => {
    if (selectedCategory === null) return;

    const ancestors = new Set<number>();
    let currentParentId = categoryById.get(selectedCategory)?.parent_id ?? null;
    while (currentParentId !== null && currentParentId !== undefined) {
      ancestors.add(currentParentId);
      currentParentId = categoryById.get(currentParentId)?.parent_id ?? null;
    }

    if (ancestors.size === 0) return;

    setCollapsedCategoryIds((prev) => {
      const next = new Set(prev);
      for (const ancestorId of ancestors) {
        next.delete(ancestorId);
      }
      return next;
    });
  }, [selectedCategory, categoryById]);

  const toggleCategoryCollapse = (categoryId: number) => {
    setCollapsedCategoryIds((prev) => {
      const next = new Set(prev);
      if (next.has(categoryId)) {
        next.delete(categoryId);
      } else {
        next.add(categoryId);
      }
      return next;
    });
  };

  const renderCategoryTree = (category: (typeof categories)[number], depth: number): JSX.Element => {
    const childCategories = categoryChildrenMap.get(category.id) || [];
    const hasChildren = childCategories.length > 0;
    const isCollapsed = collapsedCategoryIds.has(category.id);

    return (
      <li key={category.id}>
        <div className="flex items-center gap-1">
          <div style={{ width: `${depth * 12}px` }} />
          {hasChildren ? (
            <button
              type="button"
              aria-label={`${isCollapsed ? 'Expand' : 'Collapse'} ${category.name}`}
              onClick={() => toggleCategoryCollapse(category.id)}
              className="w-5 h-5 text-xs text-gray-500 hover:text-gray-700"
            >
              {isCollapsed ? '▶' : '▼'}
            </button>
          ) : (
            <span className="w-5 h-5 inline-block" />
          )}

          <button
            onClick={() => setSelectedCategory(category.id)}
            className={`flex-1 text-left px-2 py-2 rounded-md transition-colors ${
              selectedCategory === category.id
                ? 'bg-primary-50 text-primary-600'
                : 'text-gray-600 hover:bg-gray-50'
            }`}
          >
            <span className="flex items-center justify-between">
              <span className="truncate">{category.name}</span>
              <span className="text-xs text-gray-500 ml-2">{itemCountByCategory[category.id] || 0}</span>
            </span>
          </button>
        </div>

        {hasChildren && !isCollapsed && (
          <ul className="space-y-1 mt-1">
            {childCategories.map((childCategory) => renderCategoryTree(childCategory, depth + 1))}
          </ul>
        )}
      </li>
    );
  };

  const selectedCategoryObj = categories.find((category) => category.id === selectedCategory) || null;
  const selectedCategoryParent = selectedCategoryObj?.parent_id
    ? categories.find((category) => category.id === selectedCategoryObj.parent_id)
    : null;

  const searchedItems = searchTerm.trim()
    ? filteredItems.filter((item) =>
        item.name.toLowerCase().includes(searchTerm.toLowerCase()) ||
        (item.sku || '').toLowerCase().includes(searchTerm.toLowerCase())
      )
    : filteredItems;

  const openCreateModal = () => {
    const selectedIsLeaf = selectedCategory ? leafCategories.some((category) => category.id === selectedCategory) : false;
    const defaultCategoryId = selectedIsLeaf ? selectedCategory! : leafCategories[0]?.id || 0;
    setNewItem({
      category_id: defaultCategoryId,
      sku: '',
      name: '',
      price: 0,
      currency: 'USD',
      cost_type: 'hardware',
    });
    setEditingItemId(null);
    setShowCreateModal(true);
  };

  const openEditModal = (itemId: number) => {
    const item = items.find((catalogItem) => catalogItem.id === itemId);
    if (!item) return;

    setNewItem({
      category_id: item.category_id,
      sku: item.sku || '',
      name: item.name,
      description: item.description || '',
      vendor: item.vendor || '',
      price: item.price,
      currency: item.currency || 'USD',
      region: item.region || '',
      cost_type: item.cost_type,
      unit: item.unit || 'each',
      is_active: item.is_active,
    });
    setEditingItemId(item.id);
    setShowCreateModal(true);
  };

  const handleSaveItem = async () => {
    if (!newItem.name.trim() || !newItem.category_id) {
      setActionError('Name and category are required');
      setActionMessage(null);
      return;
    }

    try {
      setSaving(true);
      if (editingItemId) {
        await pricingService.updatePricingItem(editingItemId, newItem);
      } else {
        await pricingService.createPricingItem(newItem);
      }
      await refetch();
      setActionError(null);
      setActionMessage(editingItemId ? 'Catalog item updated successfully' : 'Catalog item created successfully');
      setShowCreateModal(false);
      setEditingItemId(null);
    } catch {
      setActionError(editingItemId ? 'Catalog API unavailable, item update skipped in MVP mode' : 'Catalog API unavailable, item creation skipped in MVP mode');
      setActionMessage(null);
      setShowCreateModal(false);
      setEditingItemId(null);
    } finally {
      setSaving(false);
    }
  };

  const handleDeleteItem = async (itemId: number) => {
    try {
      await pricingService.deletePricingItem(itemId);
      await refetch();
      setActionError(null);
      setActionMessage('Catalog item deleted successfully');
    } catch {
      setActionError('Delete action unavailable in MVP mode');
      setActionMessage(null);
    }
  };

  const resetCategoryForm = () => {
    setCategoryForm({
      name: '',
      description: '',
      parent_id: 0,
    });
    setEditingCategoryId(null);
  };

  const startCreateCategory = () => {
    resetCategoryForm();
  };

  const startEditCategory = (categoryId: number) => {
    const category = categories.find((c) => c.id === categoryId);
    if (!category) return;
    setEditingCategoryId(category.id);
    setCategoryForm({
      name: category.name || '',
      description: category.description || '',
      parent_id: category.parent_id || 0,
    });
  };

  const handleSaveCategory = async () => {
    const payload = {
      name: categoryForm.name.trim(),
      description: categoryForm.description.trim() || null,
      parent_id: categoryForm.parent_id || null,
      level: 0,
    };

    if (!payload.name) {
      setActionError('Category name is required');
      setActionMessage(null);
      return;
    }

    try {
      setCategorySaving(true);
      if (editingCategoryId) {
        await pricingService.updateCategory(editingCategoryId, payload);
        setActionMessage('Category updated successfully');
      } else {
        await pricingService.createCategory(payload);
        setActionMessage('Category created successfully');
      }
      await refetchCategories();
      setActionError(null);
      resetCategoryForm();
    } catch (error: any) {
      const detail = error?.response?.data?.detail;
      setActionError(typeof detail === 'string' ? detail : 'Category action failed');
      setActionMessage(null);
    } finally {
      setCategorySaving(false);
    }
  };

  const handleDeleteCategory = async (categoryId: number) => {
    const category = categories.find((c) => c.id === categoryId);
    const confirmed = window.confirm(`Delete category '${category?.name || categoryId}'?`);
    if (!confirmed) return;

    try {
      await pricingService.deleteCategory(categoryId);
      if (selectedCategory === categoryId) {
        setSelectedCategory(null);
      }
      await refetchCategories();
      setActionError(null);
      setActionMessage('Category deleted successfully');
      if (editingCategoryId === categoryId) {
        resetCategoryForm();
      }
    } catch {
      setActionError('Category delete failed');
      setActionMessage(null);
    }
  };

  const handleImportFile = async (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    if (!file) {
      return;
    }

    const lower = file.name.toLowerCase();
    if (!lower.endsWith('.csv') && !lower.endsWith('.xlsx')) {
      setActionError('Please upload a .csv or .xlsx file');
      setActionMessage(null);
      event.target.value = '';
      return;
    }

    try {
      setImporting(true);
      const result = await pricingService.importPricingItems(file);
      await refetch();
      setActionError(null);
      setActionMessage(`Import completed: ${result.created} created, ${result.skipped} skipped`);
    } catch {
      setActionError('Import failed. Please validate your file and try again.');
      setActionMessage(null);
    } finally {
      setImporting(false);
      event.target.value = '';
    }
  };

  const handleExportItems = async () => {
    try {
      setExporting(true);
      const blob = await pricingService.exportPricingItems({
        active_only: true,
        category_id: selectedCategory || undefined,
        search: searchTerm.trim() || undefined,
      });

      const url = window.URL.createObjectURL(blob);
      const anchor = document.createElement('a');
      anchor.href = url;
      anchor.download = 'pricing-items.xlsx';
      document.body.appendChild(anchor);
      anchor.click();
      anchor.remove();
      window.URL.revokeObjectURL(url);
      setActionError(null);
      setActionMessage('Pricing catalog exported successfully');
    } catch {
      setActionError('Export failed. Please try again.');
      setActionMessage(null);
    } finally {
      setExporting(false);
    }
  };

  return (
    <div className="p-6 lg:p-8 bg-gray-50 min-h-full">
      <div className="mb-6 rounded-2xl border border-gray-200 bg-white p-6 shadow-sm flex items-center justify-between">
        <div>
          <h1 className="text-2xl lg:text-3xl font-bold tracking-tight text-gray-900">Pricing Catalog</h1>
          <p className="mt-1 text-gray-600">Manage your hardware, software, and cloud pricing</p>
        </div>
        <div className="flex items-center gap-2">
          <input
            ref={fileInputRef}
            type="file"
            accept=".csv,.xlsx"
            onChange={handleImportFile}
            className="hidden"
            aria-label="Import catalog file"
          />
          <button
            onClick={() => fileInputRef.current?.click()}
            disabled={importing}
            className="px-4 py-2 border border-gray-300 text-gray-700 rounded-lg hover:bg-gray-50 transition-colors disabled:opacity-60"
          >
            {importing ? 'Importing…' : 'Import CSV/XLSX'}
          </button>
          <button
            onClick={handleExportItems}
            disabled={exporting}
            className="px-4 py-2 border border-gray-300 text-gray-700 rounded-lg hover:bg-gray-50 transition-colors disabled:opacity-60"
          >
            {exporting ? 'Exporting…' : 'Export Excel'}
          </button>
          <button
            onClick={openCreateModal}
            className="px-4 py-2 bg-primary-600 text-white rounded-lg hover:bg-primary-700 transition-colors"
          >
            Add Item
          </button>
        </div>
      </div>

      {actionError && (
        <div className="mb-4 px-4 py-2 text-sm text-amber-700 bg-amber-50 border border-amber-200 rounded-lg">
          {actionError}
        </div>
      )}

      {actionMessage && (
        <div className="mb-4 px-4 py-2 text-sm text-green-700 bg-green-50 border border-green-200 rounded-lg">
          {actionMessage}
        </div>
      )}

      <div className="flex gap-6">
        {/* Sidebar - Categories */}
        <aside className="w-64 flex-shrink-0">
          <div className="bg-white rounded-xl shadow-sm border border-gray-200 p-4">
            <div className="flex items-center justify-between mb-3">
              <h3 className="font-semibold text-gray-900">Categories</h3>
              <button
                onClick={() => {
                  setShowCategoryModal(true);
                  startCreateCategory();
                }}
                className="text-xs text-primary-600 hover:text-primary-700"
              >
                Manage
              </button>
            </div>
            <ul className="space-y-1">
              <li>
                <button
                  onClick={() => setSelectedCategory(null)}
                  className={`w-full text-left px-3 py-2.5 rounded-lg transition-colors ${
                    selectedCategory === null
                      ? 'bg-primary-50 text-primary-700 ring-1 ring-primary-100'
                      : 'text-gray-600 hover:bg-gray-50'
                  }`}
                >
                  <span className="flex items-center justify-between">
                    <span>All Items</span>
                    <span className="text-xs text-gray-500">{items.length}</span>
                  </span>
                </button>
              </li>
              {rootCategories.map((category) => renderCategoryTree(category, 0))}
            </ul>
          </div>
        </aside>

        {/* Main Content - Items */}
        <div className="flex-1">
          <div className="bg-white rounded-xl shadow-sm border border-gray-200 p-4 mb-4">
            <h3 className="font-semibold text-gray-900 mb-3">Category Information</h3>
            {selectedCategoryObj ? (
              <dl className="grid grid-cols-1 md:grid-cols-2 gap-3 text-sm">
                <div>
                  <dt className="text-gray-500">Category Name</dt>
                  <dd className="text-gray-900 font-medium">{selectedCategoryObj.name}</dd>
                </div>
                <div>
                  <dt className="text-gray-500">SKU Count</dt>
                  <dd className="text-gray-900 font-medium">{itemCountByCategory[selectedCategoryObj.id] || 0}</dd>
                </div>
                <div>
                  <dt className="text-gray-500">Level</dt>
                  <dd className="text-gray-900 font-medium">{selectedCategoryObj.level ?? 0}</dd>
                </div>
                <div>
                  <dt className="text-gray-500">Parent Category</dt>
                  <dd className="text-gray-900 font-medium">{selectedCategoryParent?.name || '-'}</dd>
                </div>
                <div className="md:col-span-2">
                  <dt className="text-gray-500">Description</dt>
                  <dd className="text-gray-900 font-medium">{selectedCategoryObj.description || '-'}</dd>
                </div>
              </dl>
            ) : (
              <p className="text-sm text-gray-600">
                Select a category to view its metadata. SKU details are shown in the table below.
              </p>
            )}
          </div>

          <div className="bg-white rounded-xl shadow-sm border border-gray-200 overflow-hidden">
            <div className="p-4 border-b border-gray-200 flex items-center justify-between">
              <h3 className="font-semibold text-gray-900">
                {selectedCategoryObj ? `${selectedCategoryObj.name} - SKU Items` : 'All SKU Items'}
                <span className="ml-2 text-sm font-normal text-gray-500">
                  ({filteredItems.length})
                </span>
              </h3>
              <input
                type="text"
                placeholder="Search items..."
                value={searchTerm}
                onChange={(e) => setSearchTerm(e.target.value)}
                className="px-3 py-2 border border-gray-300 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-primary-500"
              />
            </div>

            {itemsLoading ? (
              <div className="p-8 text-center text-gray-500">Loading...</div>
            ) : (
              <table className="w-full">
                <thead className="bg-gray-50">
                  <tr>
                    <th className="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase">SKU</th>
                    <th className="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase">Name</th>
                    <th className="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase">Type</th>
                    <th className="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase">Unit</th>
                    <th className="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase">Price</th>
                    <th className="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase">Status</th>
                    <th className="px-4 py-3 text-right text-xs font-medium text-gray-500 uppercase">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-gray-200">
                  {searchedItems.length === 0 && (
                    <tr>
                      <td className="px-4 py-4 text-sm text-gray-500" colSpan={7}>No catalog items found.</td>
                    </tr>
                  )}
                  {searchedItems.map((item) => (
                    <tr key={item.id} className="hover:bg-gray-50/70 transition-colors">
                      <td className="px-4 py-3 text-sm text-gray-900 font-mono">{item.sku}</td>
                      <td className="px-4 py-3 text-sm text-gray-900">{item.name}</td>
                      <td className="px-4 py-3 text-sm">
                        <span className={`inline-flex px-2 py-1 text-xs font-medium rounded-md ${
                          item.cost_type === 'hardware' ? 'bg-gray-100 text-gray-700' :
                          item.cost_type === 'software' ? 'bg-blue-100 text-blue-700' :
                          item.cost_type === 'cloud' ? 'bg-green-100 text-green-700' :
                          'bg-purple-100 text-purple-700'
                        }`}>
                          {item.cost_type}
                        </span>
                      </td>
                      <td className="px-4 py-3 text-sm text-gray-600">{item.unit || 'each'}</td>
                      <td className="px-4 py-3 text-sm text-gray-900">
                        {formatCurrency(item.price, item.currency)}
                      </td>
                      <td className="px-4 py-3 text-sm">
                        {item.is_active ? (
                          <span className="inline-flex items-center text-green-600">
                            <svg className="w-4 h-4 mr-1" fill="currentColor" viewBox="0 0 20 20">
                              <path fillRule="evenodd" d="M10 18a8 8 0 100-16 8 8 0 000 16zm3.707-9.293a1 1 0 00-1.414-1.414L9 10.586 7.707 9.293a1 1 0 00-1.414 1.414l2 2a1 1 0 001.414 0l4-4z" clipRule="evenodd" />
                            </svg>
                            Active
                          </span>
                        ) : (
                          <span className="text-gray-400">Inactive</span>
                        )}
                      </td>
                      <td className="px-4 py-3 text-right text-sm">
                        <button
                          onClick={() => openEditModal(item.id)}
                          className="text-primary-600 hover:text-primary-700 mr-2"
                        >
                          Edit
                        </button>
                        <button
                          onClick={() => handleDeleteItem(item.id)}
                          className="text-red-600 hover:text-red-700"
                        >
                          Delete
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </div>
        </div>
      </div>

      {showCreateModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4">
          <div className="w-full max-w-lg bg-white rounded-2xl shadow-xl border border-gray-200">
            <div className="px-4 py-3 border-b border-gray-200 flex items-center justify-between">
              <h2 className="text-lg font-semibold text-gray-900">{editingItemId ? 'Edit Catalog Item' : 'Create Catalog Item'}</h2>
              <button
                onClick={() => {
                  setShowCreateModal(false);
                  setEditingItemId(null);
                }}
                className="text-gray-500 hover:text-gray-700"
              >
                ✕
              </button>
            </div>
            <div className="p-4 space-y-4">
              <div>
                <label className="block text-sm font-medium text-gray-700 mb-1">Name</label>
                <input
                  value={newItem.name}
                  onChange={(e) => setNewItem((prev) => ({ ...prev, name: e.target.value }))}
                  className="w-full px-3 py-2 border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-primary-500"
                />
              </div>
              <div className="grid grid-cols-2 gap-4">
                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-1">SKU</label>
                  <input
                    value={newItem.sku || ''}
                    onChange={(e) => setNewItem((prev) => ({ ...prev, sku: e.target.value }))}
                    className="w-full px-3 py-2 border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-primary-500"
                  />
                </div>
                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-1">Price</label>
                  <input
                    type="number"
                    min={0}
                    value={newItem.price}
                    onChange={(e) => setNewItem((prev) => ({ ...prev, price: Number(e.target.value) }))}
                    className="w-full px-3 py-2 border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-primary-500"
                  />
                </div>
              </div>
              <div className="grid grid-cols-2 gap-4">
                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-1">Category</label>
                  <select
                    value={newItem.category_id}
                    onChange={(e) => setNewItem((prev) => ({ ...prev, category_id: Number(e.target.value) }))}
                    className="w-full px-3 py-2 border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-primary-500"
                  >
                    <option value={0}>Select Category</option>
                    {leafCategories.map((category) => (
                      <option key={category.id} value={category.id}>{category.name}</option>
                    ))}
                  </select>
                  <p className="mt-1 text-xs text-gray-500">Only leaf categories can contain SKU items.</p>
                </div>
                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-1">Cost Type</label>
                  <select
                    value={newItem.cost_type}
                    onChange={(e) => setNewItem((prev) => ({ ...prev, cost_type: e.target.value as PricingItemCreate['cost_type'] }))}
                    className="w-full px-3 py-2 border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-primary-500"
                  >
                    <option value="hardware">hardware</option>
                    <option value="software">software</option>
                    <option value="cloud">cloud</option>
                    <option value="man_day">man_day</option>
                  </select>
                </div>
              </div>
              <div className="grid grid-cols-2 gap-4">
                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-1">Unit</label>
                  <input
                    value={newItem.unit || 'each'}
                    onChange={(e) => setNewItem((prev) => ({ ...prev, unit: e.target.value }))}
                    className="w-full px-3 py-2 border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-primary-500"
                    placeholder="e.g., each, hour, GB-month, year"
                  />
                  <p className="mt-1 text-xs text-gray-500">Unit of measure for pricing</p>
                </div>
                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-1">Currency</label>
                  <select
                    value={newItem.currency || 'USD'}
                    onChange={(e) => setNewItem((prev) => ({ ...prev, currency: e.target.value }))}
                    className="w-full px-3 py-2 border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-primary-500"
                  >
                    <option value="USD">USD</option>
                    <option value="SGD">SGD</option>
                    <option value="EUR">EUR</option>
                    <option value="GBP">GBP</option>
                  </select>
                </div>
              </div>
              <div>
                <label className="block text-sm font-medium text-gray-700 mb-1">Vendor</label>
                <input
                  value={newItem.vendor || ''}
                  onChange={(e) => setNewItem((prev) => ({ ...prev, vendor: e.target.value }))}
                  className="w-full px-3 py-2 border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-primary-500"
                  placeholder="e.g., Dell, HPE, AWS"
                />
              </div>
              <div>
                <label className="block text-sm font-medium text-gray-700 mb-1">Description</label>
                <textarea
                  value={newItem.description || ''}
                  onChange={(e) => setNewItem((prev) => ({ ...prev, description: e.target.value }))}
                  className="w-full px-3 py-2 border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-primary-500"
                  rows={2}
                  placeholder="Optional description"
                />
              </div>
            </div>
            <div className="px-4 py-3 border-t border-gray-200 flex justify-end gap-2">
              <button
                onClick={() => {
                  setShowCreateModal(false);
                  setEditingItemId(null);
                }}
                className="px-4 py-2 border border-gray-300 text-gray-700 rounded-lg hover:bg-gray-50"
              >
                Cancel
              </button>
              <button
                onClick={handleSaveItem}
                disabled={saving}
                className="px-4 py-2 bg-primary-600 text-white rounded-lg hover:bg-primary-700 disabled:opacity-60"
              >
                {saving ? 'Saving…' : (editingItemId ? 'Save Changes' : 'Create Item')}
              </button>
            </div>
          </div>
        </div>
      )}

      {showCategoryModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4">
          <div className="w-full max-w-3xl bg-white rounded-2xl shadow-xl border border-gray-200">
            <div className="px-4 py-3 border-b border-gray-200 flex items-center justify-between">
              <h2 className="text-lg font-semibold text-gray-900">Manage Categories</h2>
              <button
                onClick={() => setShowCategoryModal(false)}
                className="text-gray-500 hover:text-gray-700"
              >
                ✕
              </button>
            </div>

            <div className="p-4 grid grid-cols-1 lg:grid-cols-2 gap-6">
              <div>
                <h3 className="text-sm font-semibold text-gray-900 mb-2">Existing Categories</h3>
                <div className="border border-gray-200 rounded-lg divide-y divide-gray-200 max-h-72 overflow-y-auto">
                  {categories.map((category) => (
                    <div key={category.id} className="p-3 flex items-center justify-between">
                      <div>
                        <p className="text-sm font-medium text-gray-900">{category.name}</p>
                        <p className="text-xs text-gray-500">Level {category.level ?? 0}</p>
                      </div>
                      <div className="flex gap-2">
                        <button
                          onClick={() => startEditCategory(category.id)}
                          className="text-xs text-primary-600 hover:text-primary-700"
                        >
                          Edit
                        </button>
                        <button
                          onClick={() => handleDeleteCategory(category.id)}
                          className="text-xs text-red-600 hover:text-red-700"
                        >
                          Delete
                        </button>
                      </div>
                    </div>
                  ))}
                </div>
              </div>

              <div>
                <h3 className="text-sm font-semibold text-gray-900 mb-2">
                  {editingCategoryId ? 'Edit Category' : 'Create Category'}
                </h3>
                <div className="space-y-3">
                  <div>
                    <label className="block text-sm font-medium text-gray-700 mb-1">Name</label>
                    <input
                      value={categoryForm.name}
                      onChange={(e) => setCategoryForm((prev) => ({ ...prev, name: e.target.value }))}
                      className="w-full px-3 py-2 border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-primary-500"
                    />
                  </div>
                  <div>
                    <label className="block text-sm font-medium text-gray-700 mb-1">Description</label>
                    <input
                      value={categoryForm.description}
                      onChange={(e) => setCategoryForm((prev) => ({ ...prev, description: e.target.value }))}
                      className="w-full px-3 py-2 border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-primary-500"
                    />
                  </div>
                  <div>
                    <label className="block text-sm font-medium text-gray-700 mb-1">Parent Category</label>
                    <select
                      value={categoryForm.parent_id}
                      onChange={(e) => setCategoryForm((prev) => ({ ...prev, parent_id: Number(e.target.value) }))}
                      className="w-full px-3 py-2 border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-primary-500"
                    >
                      <option value={0}>None</option>
                      {categories
                        .filter((category) => !invalidParentIdsForEditing.has(category.id))
                        .map((category) => (
                          <option key={category.id} value={category.id}>{category.name}</option>
                        ))}
                    </select>
                  </div>
                  <div className="flex gap-2">
                    <button
                      onClick={handleSaveCategory}
                      disabled={categorySaving}
                      className="px-4 py-2 bg-primary-600 text-white rounded-lg hover:bg-primary-700 disabled:opacity-60"
                    >
                      {categorySaving ? 'Saving…' : (editingCategoryId ? 'Update Category' : 'Create Category')}
                    </button>
                    <button
                      onClick={startCreateCategory}
                      className="px-4 py-2 border border-gray-300 text-gray-700 rounded-lg hover:bg-gray-50"
                    >
                      Reset
                    </button>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
