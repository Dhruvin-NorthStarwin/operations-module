// Inventory Management JavaScript
class InventoryManager {
    constructor() {
        this.apiBaseUrl = '/api/inventory';
        this.currentTab = 'dashboard';
        this.materials = [];
        this.prepItems = [];
        this.alerts = [];
        this.editingMaterialId = null;
        this.editingPrepItemId = null;
        
        this.init();
    }

    init() {
        this.setupEventListeners();
        this.loadDashboardData();
        this.showTab('dashboard');
    }

    setupEventListeners() {
        // Tab switching
        document.querySelectorAll('.tab-btn').forEach(btn => {
            btn.addEventListener('click', (e) => {
                const tabName = e.target.getAttribute('onclick').match(/'([^']+)'/)[1];
                this.showTab(tabName);
            });
        });

        // Modal close on outside click
        window.addEventListener('click', (e) => {
            if (e.target.classList.contains('modal')) {
                this.closeModal(e.target.id);
            }
        });
    }

    // API Methods
    async apiCall(endpoint, method = 'GET', data = null) {
        try {
            this.showLoading(true);
            
            const config = {
                method,
                headers: {
                    'Content-Type': 'application/json',
                }
            };

            if (data) {
                config.body = JSON.stringify(data);
            }

            const response = await fetch(this.apiBaseUrl + endpoint, config);
            
            if (!response.ok) {
                const errorData = await response.json().catch(() => ({ message: 'Network error' }));
                throw new Error(errorData.message || `HTTP ${response.status}`);
            }

            const result = await response.json();
            return result.data || result;
        } catch (error) {
            console.error('API Error:', error);
            this.showToast(error.message, 'error');
            throw error;
        } finally {
            this.showLoading(false);
        }
    }

    // Dashboard Methods
    async loadDashboardData() {
        try {
            const [materials, prepItems, lowStock, alerts] = await Promise.all([
                this.apiCall('/raw-materials'),
                this.apiCall('/prep-items'),
                this.apiCall('/low-stock'),
                this.apiCall('/alerts?unacknowledged_only=true')
            ]);

            this.materials = materials;
            this.prepItems = prepItems;
            this.alerts = alerts;

            this.updateDashboardMetrics();
            this.updateRecentAlerts();
            this.updateLowStockItems(lowStock);
            this.updateAlertBadge();
        } catch (error) {
            console.error('Failed to load dashboard data:', error);
        }
    }

    updateDashboardMetrics() {
        const lowStockMaterials = this.materials.filter(m => 
            m.current_stock <= m.minimum_stock
        ).length;

        const totalValue = this.materials.reduce((sum, m) => 
            sum + (m.current_stock * m.cost_per_unit), 0
        );

        const criticalAlerts = this.alerts.filter(a => 
            a.severity === 'critical' && !a.is_acknowledged
        ).length;

        document.getElementById('total-raw-materials').textContent = this.materials.length;
        document.getElementById('total-prep-items').textContent = this.prepItems.length;
        document.getElementById('low-stock-materials').textContent = `${lowStockMaterials} low stock`;
        document.getElementById('total-value').textContent = `£${totalValue.toFixed(2)}`;
        document.getElementById('critical-alerts').textContent = criticalAlerts;
    }

    updateRecentAlerts() {
        const alertsContainer = document.getElementById('recent-alerts-list');
        
        if (this.alerts.length === 0) {
            alertsContainer.innerHTML = `
                <div class="no-alerts">
                    <i class="fas fa-check-circle"></i>
                    <p>No recent alerts</p>
                </div>
            `;
            return;
        }

        const recentAlerts = this.alerts.slice(0, 5);
        alertsContainer.innerHTML = recentAlerts.map(alert => `
            <div class="alert-card ${alert.severity}">
                <div class="alert-icon">
                    <i class="fas fa-exclamation-triangle"></i>
                </div>
                <div class="alert-content">
                    <div class="alert-badges">
                        <span class="status-badge ${alert.severity}">${alert.severity.toUpperCase()}</span>
                        <span class="category-badge">${alert.alert_type.replace('_', ' ').toUpperCase()}</span>
                    </div>
                    <div class="alert-message">${alert.message}</div>
                    <div class="alert-details">
                        Current: ${alert.current_level} | Threshold: ${alert.threshold_level}
                    </div>
                </div>
            </div>
        `).join('');
    }

    updateLowStockItems(lowStock) {
        const lowStockContainer = document.getElementById('low-stock-list');
        const lowStockMaterials = lowStock.raw_materials || [];
        
        if (lowStockMaterials.length === 0) {
            lowStockContainer.innerHTML = `
                <div class="no-items">
                    <i class="fas fa-check-circle"></i>
                    <p>All items are well stocked</p>
                </div>
            `;
            return;
        }

        lowStockContainer.innerHTML = lowStockMaterials.slice(0, 5).map(material => {
            const percentage = Math.max(0, Math.min(100, (material.current_stock / material.minimum_stock) * 100));
            const status = material.current_stock <= 0 ? 'danger' : 
                          material.current_stock <= material.minimum_stock ? 'warning' : 'success';
            
            return `
                <div style="padding: 1rem; border-bottom: 1px solid var(--border-color);">
                    <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 0.5rem;">
                        <div>
                            <div style="font-weight: 500;">${material.material_name}</div>
                            <div style="font-size: 0.875rem; color: var(--text-secondary);">
                                ${material.current_stock} / ${material.minimum_stock} ${material.base_unit}
                            </div>
                        </div>
                        <span class="status-badge ${status === 'danger' ? 'out-of-stock' : 'low-stock'}">
                            ${material.current_stock <= 0 ? 'Out of Stock' : 'Low Stock'}
                        </span>
                    </div>
                    <div class="progress-bar">
                        <div class="progress-fill ${status}" style="width: ${percentage}%"></div>
                    </div>
                </div>
            `;
        }).join('');
    }

    updateAlertBadge() {
        const alertBadge = document.getElementById('alert-badge');
        const criticalAlerts = this.alerts.filter(a => 
            (a.severity === 'critical' || a.severity === 'high') && !a.is_acknowledged
        ).length;

        if (criticalAlerts > 0) {
            alertBadge.textContent = criticalAlerts;
            alertBadge.style.display = 'flex';
        } else {
            alertBadge.style.display = 'none';
        }
    }

    // Tab Management
    showTab(tabName) {
        // Update tab buttons
        document.querySelectorAll('.tab-btn').forEach(btn => {
            btn.classList.remove('active');
        });
        document.querySelector(`[onclick="showTab('${tabName}')"]`)?.classList.add('active');

        // Update tab content
        document.querySelectorAll('.tab-content').forEach(content => {
            content.classList.remove('active');
        });
        document.getElementById(tabName)?.classList.add('active');

        this.currentTab = tabName;

        // Load tab-specific data
        switch (tabName) {
            case 'raw-materials':
                this.loadRawMaterials();
                break;
            case 'prep-items':
                this.loadPrepItems();
                break;
            case 'alerts':
                this.loadAlerts();
                break;
        }
    }

    // Raw Materials Methods
    async loadRawMaterials() {
        try {
            this.materials = await this.apiCall('/raw-materials');
            this.renderMaterialsTable();
        } catch (error) {
            console.error('Failed to load raw materials:', error);
        }
    }

    renderMaterialsTable() {
        const tbody = document.getElementById('materials-tbody');
        
        if (this.materials.length === 0) {
            tbody.innerHTML = `
                <tr>
                    <td colspan="7" style="text-align: center; padding: 2rem; color: var(--text-secondary);">
                        <i class="fas fa-boxes" style="font-size: 2rem; margin-bottom: 0.5rem; display: block;"></i>
                        No raw materials found
                    </td>
                </tr>
            `;
            return;
        }

        tbody.innerHTML = this.materials.map(material => {
            const stockStatus = this.getStockStatus(material.current_stock, material.minimum_stock, material.reorder_point);
            
            return `
                <tr>
                    <td>
                        <div>
                            <div style="font-weight: 500;">${material.material_name}</div>
                            <div style="font-size: 0.875rem; color: var(--text-secondary);">${material.material_code}</div>
                        </div>
                    </td>
                    <td>
                        <span class="category-badge">${material.material_category}</span>
                    </td>
                    <td>
                        <div>
                            <div style="font-weight: 500;">${material.current_stock} ${material.base_unit}</div>
                            <div style="font-size: 0.875rem; color: var(--text-secondary);">
                                Min: ${material.minimum_stock} ${material.base_unit}
                            </div>
                        </div>
                    </td>
                    <td>${material.currency} ${material.cost_per_unit.toFixed(2)}</td>
                    <td>
                        <span class="status-badge ${stockStatus.class}">${stockStatus.text}</span>
                    </td>
                    <td>${material.supplier_name || 'Not set'}</td>
                    <td>
                        <div class="actions-dropdown">
                            <button class="dropdown-toggle" onclick="toggleDropdown(this)">
                                <i class="fas fa-ellipsis-v"></i>
                            </button>
                            <div class="dropdown-menu">
                                <button class="dropdown-item" onclick="inventoryManager.editMaterial(${material.id})">
                                    <i class="fas fa-edit"></i> Edit
                                </button>
                                <button class="dropdown-item danger" onclick="inventoryManager.deleteMaterial(${material.id})">
                                    <i class="fas fa-trash"></i> Delete
                                </button>
                            </div>
                        </div>
                    </td>
                </tr>
            `;
        }).join('');
    }

    getStockStatus(current, minimum, reorderPoint) {
        if (current <= 0) {
            return { class: 'out-of-stock', text: 'Out of Stock' };
        } else if (current <= reorderPoint) {
            return { class: 'reorder', text: 'Reorder Now' };
        } else if (current <= minimum) {
            return { class: 'low-stock', text: 'Low Stock' };
        }
        return { class: 'in-stock', text: 'In Stock' };
    }

    filterMaterials() {
        const search = document.getElementById('material-search').value.toLowerCase();
        const category = document.getElementById('material-category-filter').value;
        
        let filtered = this.materials;

        if (search) {
            filtered = filtered.filter(material => 
                material.material_name.toLowerCase().includes(search) ||
                material.material_code.toLowerCase().includes(search)
            );
        }

        if (category) {
            filtered = filtered.filter(material => material.material_category === category);
        }

        // Temporarily store filtered results and re-render
        const originalMaterials = this.materials;
        this.materials = filtered;
        this.renderMaterialsTable();
        this.materials = originalMaterials;
    }

    // Prep Items Methods
    async loadPrepItems() {
        try {
            this.prepItems = await this.apiCall('/prep-items');
            this.renderPrepItemsTable();
        } catch (error) {
            console.error('Failed to load prep items:', error);
        }
    }

    renderPrepItemsTable() {
        const tbody = document.getElementById('prep-items-tbody');
        
        if (this.prepItems.length === 0) {
            tbody.innerHTML = `
                <tr>
                    <td colspan="7" style="text-align: center; padding: 2rem; color: var(--text-secondary);">
                        <i class="fas fa-chef-hat" style="font-size: 2rem; margin-bottom: 0.5rem; display: block;"></i>
                        No prep items found
                    </td>
                </tr>
            `;
            return;
        }

        tbody.innerHTML = this.prepItems.map(prepItem => `
            <tr>
                <td>
                    <div>
                        <div style="font-weight: 500;">${prepItem.prep_item_name}</div>
                        <div style="font-size: 0.875rem; color: var(--text-secondary);">${prepItem.prep_item_code}</div>
                    </div>
                </td>
                <td>
                    <span class="category-badge">${prepItem.category}</span>
                </td>
                <td>${prepItem.yield_quantity} ${prepItem.yield_unit}</td>
                <td>
                    <div style="display: flex; align-items: center; gap: 0.25rem;">
                        <i class="fas fa-clock" style="color: var(--text-secondary);"></i>
                        ${prepItem.prep_time_minutes}m
                    </div>
                </td>
                <td>
                    <div style="display: flex; align-items: center; gap: 0.25rem;">
                        <i class="fas fa-pound-sign" style="color: var(--text-secondary);"></i>
                        ${prepItem.cost_per_portion.toFixed(2)}
                    </div>
                </td>
                <td>${prepItem.shelf_life_hours}h</td>
                <td>
                    <div class="actions-dropdown">
                        <button class="dropdown-toggle" onclick="toggleDropdown(this)">
                            <i class="fas fa-ellipsis-v"></i>
                        </button>
                        <div class="dropdown-menu">
                            <button class="dropdown-item" onclick="inventoryManager.editPrepItem(${prepItem.id})">
                                <i class="fas fa-edit"></i> Edit
                            </button>
                            <button class="dropdown-item danger" onclick="inventoryManager.deletePrepItem(${prepItem.id})">
                                <i class="fas fa-trash"></i> Delete
                            </button>
                        </div>
                    </div>
                </td>
            </tr>
        `).join('');
    }

    filterPrepItems() {
        const search = document.getElementById('prep-search').value.toLowerCase();
        const category = document.getElementById('prep-category-filter').value;
        
        let filtered = this.prepItems;

        if (search) {
            filtered = filtered.filter(prepItem => 
                prepItem.prep_item_name.toLowerCase().includes(search) ||
                prepItem.prep_item_code.toLowerCase().includes(search)
            );
        }

        if (category) {
            filtered = filtered.filter(prepItem => prepItem.category === category);
        }

        // Temporarily store filtered results and re-render
        const originalPrepItems = this.prepItems;
        this.prepItems = filtered;
        this.renderPrepItemsTable();
        this.prepItems = originalPrepItems;
    }

    // Alerts Methods
    async loadAlerts() {
        try {
            this.alerts = await this.apiCall('/alerts');
            this.renderAlerts();
        } catch (error) {
            console.error('Failed to load alerts:', error);
        }
    }

    renderAlerts() {
        const container = document.getElementById('alerts-container');
        
        if (this.alerts.length === 0) {
            container.innerHTML = `
                <div style="text-align: center; padding: 3rem; background: var(--card-background); border-radius: 0.5rem; border: 1px solid var(--border-color);">
                    <i class="fas fa-check-circle" style="font-size: 3rem; color: var(--success-color); margin-bottom: 1rem;"></i>
                    <h3 style="margin-bottom: 0.5rem;">No alerts found</h3>
                    <p style="color: var(--text-secondary);">All alerts have been acknowledged or there are no current issues.</p>
                </div>
            `;
            return;
        }

        container.innerHTML = this.alerts.map(alert => `
            <div class="alert-card ${alert.severity}">
                <div class="alert-icon">
                    <i class="fas fa-${this.getAlertIcon(alert.alert_type)}"></i>
                </div>
                <div class="alert-content">
                    <div class="alert-badges">
                        <span class="status-badge ${alert.severity}">${alert.severity.toUpperCase()}</span>
                        <span class="category-badge">${alert.alert_type.replace('_', ' ').toUpperCase()}</span>
                        ${alert.is_acknowledged ? '<span class="status-badge in-stock"><i class="fas fa-check-circle"></i> Acknowledged</span>' : ''}
                    </div>
                    <div class="alert-message">${alert.message}</div>
                    <div class="alert-details">
                        Current Level: <strong>${alert.current_level}</strong> | 
                        Threshold: <strong>${alert.threshold_level}</strong><br>
                        Created: ${new Date(alert.created_at).toLocaleString()}
                        ${alert.is_acknowledged && alert.acknowledged_at ? `<br>Acknowledged: ${new Date(alert.acknowledged_at).toLocaleString()}` : ''}
                    </div>
                </div>
                ${!alert.is_acknowledged ? `
                    <button class="btn btn-outline" onclick="inventoryManager.acknowledgeAlert(${alert.id})">
                        <i class="fas fa-check-circle"></i> Acknowledge
                    </button>
                ` : ''}
            </div>
        `).join('');
    }

    getAlertIcon(alertType) {
        switch (alertType) {
            case 'low_stock':
            case 'reorder_needed':
                return 'boxes';
            case 'expiry_warning':
                return 'clock';
            case 'overstock':
                return 'exclamation-triangle';
            default:
                return 'exclamation-triangle';
        }
    }

    async acknowledgeAlert(alertId) {
        try {
            await this.apiCall(`/alerts/${alertId}/acknowledge`, 'POST', { user_id: 1 });
            this.showToast('Alert acknowledged successfully', 'success');
            this.loadAlerts();
            this.loadDashboardData(); // Refresh dashboard
        } catch (error) {
            console.error('Failed to acknowledge alert:', error);
        }
    }

    // Modal Methods
    showAddMaterialModal() {
        this.editingMaterialId = null;
        document.getElementById('material-modal-title').textContent = 'Add Raw Material';
        document.getElementById('material-form').reset();
        this.showModal('add-material-modal');
    }

    showAddPrepItemModal() {
        this.editingPrepItemId = null;
        document.getElementById('prep-modal-title').textContent = 'Add Prep Item';
        document.getElementById('prep-item-form').reset();
        this.showModal('add-prep-item-modal');
    }

    editMaterial(materialId) {
        const material = this.materials.find(m => m.id === materialId);
        if (!material) return;

        this.editingMaterialId = materialId;
        document.getElementById('material-modal-title').textContent = 'Edit Raw Material';
        
        // Populate form
        document.getElementById('material-name').value = material.material_name;
        document.getElementById('material-code').value = material.material_code;
        document.getElementById('material-category').value = material.material_category;
        document.getElementById('material-unit').value = material.base_unit;
        document.getElementById('material-cost').value = material.cost_per_unit;
        document.getElementById('material-current-stock').value = material.current_stock;
        document.getElementById('material-min-stock').value = material.minimum_stock;
        document.getElementById('material-reorder-point').value = material.reorder_point;
        document.getElementById('material-description').value = material.description || '';
        document.getElementById('material-supplier').value = material.supplier_name || '';
        document.getElementById('material-shelf-life').value = material.shelf_life_days;

        this.showModal('add-material-modal');
    }

    editPrepItem(prepItemId) {
        const prepItem = this.prepItems.find(p => p.id === prepItemId);
        if (!prepItem) return;

        this.editingPrepItemId = prepItemId;
        document.getElementById('prep-modal-title').textContent = 'Edit Prep Item';
        
        // Populate form
        document.getElementById('prep-name').value = prepItem.prep_item_name;
        document.getElementById('prep-code').value = prepItem.prep_item_code;
        document.getElementById('prep-category').value = prepItem.category;
        document.getElementById('prep-yield-quantity').value = prepItem.yield_quantity;
        document.getElementById('prep-yield-unit').value = prepItem.yield_unit;
        document.getElementById('prep-portion-size').value = prepItem.portion_size;
        document.getElementById('prep-time').value = prepItem.prep_time_minutes;
        document.getElementById('prep-shelf-life').value = prepItem.shelf_life_hours;
        document.getElementById('prep-description').value = prepItem.description || '';

        this.showModal('add-prep-item-modal');
    }

    showModal(modalId) {
        document.getElementById(modalId).classList.add('active');
        document.body.style.overflow = 'hidden';
    }

    closeModal(modalId) {
        document.getElementById(modalId).classList.remove('active');
        document.body.style.overflow = 'auto';
    }

    // Form Handlers
    async saveMaterial(event) {
        event.preventDefault();
        
        const formData = {
            restaurant_id: 1, // Default restaurant ID
            material_name: document.getElementById('material-name').value,
            material_code: document.getElementById('material-code').value,
            material_category: document.getElementById('material-category').value,
            base_unit: document.getElementById('material-unit').value,
            cost_per_unit: parseFloat(document.getElementById('material-cost').value),
            current_stock: parseFloat(document.getElementById('material-current-stock').value) || 0,
            minimum_stock: parseFloat(document.getElementById('material-min-stock').value) || 0,
            reorder_point: parseFloat(document.getElementById('material-reorder-point').value) || 0,
            description: document.getElementById('material-description').value,
            supplier_name: document.getElementById('material-supplier').value,
            shelf_life_days: parseInt(document.getElementById('material-shelf-life').value) || 0,
            currency: 'GBP',
            is_active: true
        };

        try {
            if (this.editingMaterialId) {
                await this.apiCall(`/raw-materials/${this.editingMaterialId}`, 'PUT', formData);
                this.showToast('Raw material updated successfully', 'success');
            } else {
                await this.apiCall('/raw-materials', 'POST', formData);
                this.showToast('Raw material created successfully', 'success');
            }

            this.closeModal('add-material-modal');
            this.loadRawMaterials();
            this.loadDashboardData();
        } catch (error) {
            console.error('Failed to save material:', error);
        }
    }

    async savePrepItem(event) {
        event.preventDefault();
        
        const formData = {
            restaurant_id: 1, // Default restaurant ID
            prep_item_name: document.getElementById('prep-name').value,
            prep_item_code: document.getElementById('prep-code').value,
            category: document.getElementById('prep-category').value,
            yield_quantity: parseFloat(document.getElementById('prep-yield-quantity').value),
            yield_unit: document.getElementById('prep-yield-unit').value,
            portion_size: parseFloat(document.getElementById('prep-portion-size').value) || 0,
            prep_time_minutes: parseInt(document.getElementById('prep-time').value) || 0,
            shelf_life_hours: parseInt(document.getElementById('prep-shelf-life').value) || 0,
            description: document.getElementById('prep-description').value,
            labor_cost_per_hour: 15.0, // Default value
            total_cost_per_yield: 0.0,
            cost_per_portion: 0.0,
            is_active: true
        };

        try {
            if (this.editingPrepItemId) {
                await this.apiCall(`/prep-items/${this.editingPrepItemId}`, 'PUT', formData);
                this.showToast('Prep item updated successfully', 'success');
            } else {
                await this.apiCall('/prep-items', 'POST', formData);
                this.showToast('Prep item created successfully', 'success');
            }

            this.closeModal('add-prep-item-modal');
            this.loadPrepItems();
            this.loadDashboardData();
        } catch (error) {
            console.error('Failed to save prep item:', error);
        }
    }

    async deleteMaterial(materialId) {
        const material = this.materials.find(m => m.id === materialId);
        if (!material) return;

        if (confirm(`Are you sure you want to delete "${material.material_name}"?`)) {
            try {
                await this.apiCall(`/raw-materials/${materialId}`, 'DELETE');
                this.showToast('Raw material deleted successfully', 'success');
                this.loadRawMaterials();
                this.loadDashboardData();
            } catch (error) {
                console.error('Failed to delete material:', error);
            }
        }
    }

    async deletePrepItem(prepItemId) {
        const prepItem = this.prepItems.find(p => p.id === prepItemId);
        if (!prepItem) return;

        if (confirm(`Are you sure you want to delete "${prepItem.prep_item_name}"?`)) {
            try {
                await this.apiCall(`/prep-items/${prepItemId}`, 'DELETE');
                this.showToast('Prep item deleted successfully', 'success');
                this.loadPrepItems();
                this.loadDashboardData();
            } catch (error) {
                console.error('Failed to delete prep item:', error);
            }
        }
    }

    // Utility Methods
    showLoading(show) {
        const overlay = document.getElementById('loading-overlay');
        if (show) {
            overlay.classList.add('active');
        } else {
            overlay.classList.remove('active');
        }
    }

    showToast(message, type = 'info') {
        const container = document.getElementById('toast-container');
        const toast = document.createElement('div');
        toast.className = `toast ${type}`;
        
        const icon = type === 'success' ? 'check-circle' : 
                     type === 'error' ? 'exclamation-circle' : 
                     type === 'warning' ? 'exclamation-triangle' : 
                     'info-circle';

        toast.innerHTML = `
            <i class="fas fa-${icon}"></i>
            <span>${message}</span>
        `;

        container.appendChild(toast);

        // Auto remove after 5 seconds
        setTimeout(() => {
            if (toast.parentNode) {
                toast.parentNode.removeChild(toast);
            }
        }, 5000);
    }
}

// Global functions
function showTab(tabName) {
    inventoryManager.showTab(tabName);
}

function showAddMaterialModal() {
    inventoryManager.showAddMaterialModal();
}

function showAddPrepItemModal() {
    inventoryManager.showAddPrepItemModal();
}

function closeModal(modalId) {
    inventoryManager.closeModal(modalId);
}

function saveMaterial(event) {
    return inventoryManager.saveMaterial(event);
}

function savePrepItem(event) {
    return inventoryManager.savePrepItem(event);
}

function filterMaterials() {
    inventoryManager.filterMaterials();
}

function filterPrepItems() {
    inventoryManager.filterPrepItems();
}

function toggleActiveFilter(type) {
    // Implementation for active filter toggle
    const button = document.getElementById(`${type}-active-filter`);
    button.classList.toggle('active');
}

function toggleDropdown(button) {
    // Close all other dropdowns
    document.querySelectorAll('.dropdown-menu').forEach(menu => {
        if (menu !== button.nextElementSibling) {
            menu.classList.remove('active');
        }
    });
    
    // Toggle current dropdown
    const dropdown = button.nextElementSibling;
    dropdown.classList.toggle('active');
}

// Close dropdowns when clicking outside
document.addEventListener('click', (e) => {
    if (!e.target.closest('.actions-dropdown')) {
        document.querySelectorAll('.dropdown-menu').forEach(menu => {
            menu.classList.remove('active');
        });
    }
});

// Initialize app
let inventoryManager;
document.addEventListener('DOMContentLoaded', () => {
    inventoryManager = new InventoryManager();
});
