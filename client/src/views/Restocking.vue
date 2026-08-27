<template>
  <div class="restocking">
    <div class="page-header">
      <h2>{{ t('restocking.title') }}</h2>
      <p>{{ t('restocking.description') }}</p>
    </div>

    <div v-if="loading && !result" class="loading">{{ t('common.loading') }}</div>
    <div v-else-if="error" class="error">{{ error }}</div>
    <div v-else>
      <div class="card budget-card">
        <div class="budget-label">{{ t('restocking.budgetLabel') }}</div>
        <div class="budget-value">{{ currencySymbol }}{{ budget.toLocaleString() }}</div>
        <input
          type="range"
          min="0"
          max="10000"
          step="100"
          v-model.number="budget"
          @input="onBudgetInput"
          class="budget-slider"
          :style="sliderStyle"
        >
      </div>

      <div class="stats-grid" v-if="result">
        <div class="stat-card info">
          <div class="stat-label">{{ t('restocking.budgetLabel') }}</div>
          <div class="stat-value">{{ currencySymbol }}{{ result.budget.toLocaleString() }}</div>
        </div>
        <div class="stat-card success">
          <div class="stat-label">{{ t('restocking.totalCost') }}</div>
          <div class="stat-value">{{ currencySymbol }}{{ result.total_cost.toLocaleString() }}</div>
        </div>
        <div class="stat-card warning">
          <div class="stat-label">{{ t('restocking.remainingBudget') }}</div>
          <div class="stat-value">{{ currencySymbol }}{{ result.remaining_budget.toLocaleString() }}</div>
        </div>
      </div>

      <div class="card" v-if="result">
        <div class="card-header">
          <h3 class="card-title">{{ t('restocking.recommendations') }} ({{ result.recommendations.length }})</h3>
          <button
            class="place-order-btn"
            :disabled="result.recommendations.length === 0 || placingOrder"
            @click="placeOrder"
          >
            {{ placingOrder ? t('restocking.placingOrder') : t('restocking.placeOrder') }}
          </button>
        </div>

        <div v-if="result.recommendations.length === 0" class="empty-state">
          {{ t('restocking.noRecommendations') }}
        </div>
        <div v-else class="table-container">
          <table>
            <thead>
              <tr>
                <th>{{ t('restocking.table.sku') }}</th>
                <th>{{ t('restocking.table.itemName') }}</th>
                <th>{{ t('restocking.table.trend') }}</th>
                <th>{{ t('restocking.table.neededQty') }}</th>
                <th>{{ t('restocking.table.orderQty') }}</th>
                <th>{{ t('restocking.table.unitCost') }}</th>
                <th>{{ t('restocking.table.subtotal') }}</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="rec in result.recommendations" :key="rec.item_sku">
                <td><strong>{{ rec.item_sku }}</strong></td>
                <td>{{ rec.item_name }}</td>
                <td>
                  <span :class="['badge', rec.trend]">
                    {{ t(`trends.${rec.trend}`) }}
                  </span>
                </td>
                <td>{{ rec.recommended_quantity }}</td>
                <td>
                  {{ rec.quantity }}
                  <span v-if="!rec.fully_funded" class="partial-tag">({{ t('restocking.table.partial') }})</span>
                </td>
                <td>{{ currencySymbol }}{{ rec.unit_cost.toLocaleString() }}</td>
                <td><strong>{{ currencySymbol }}{{ rec.subtotal.toLocaleString() }}</strong></td>
              </tr>
            </tbody>
          </table>
        </div>

        <div v-if="orderSuccess" class="success-banner">
          {{ t('restocking.orderSuccess', { orderNumber: orderSuccess.order_number, days: orderSuccess.lead_time_days }) }}
          <router-link to="/orders">{{ t('restocking.viewInOrders') }}</router-link>
        </div>
      </div>
    </div>
  </div>
</template>

<script>
import { ref, computed, onMounted, onBeforeUnmount } from 'vue'
import { api } from '../api'
import { useI18n } from '../composables/useI18n'

export default {
  name: 'Restocking',
  setup() {
    const { t, currentCurrency } = useI18n()

    const currencySymbol = computed(() => {
      return currentCurrency.value === 'JPY' ? '¥' : '$'
    })

    const budget = ref(2000)
    const loading = ref(true)
    const error = ref(null)
    const result = ref(null)
    const placingOrder = ref(false)
    const orderSuccess = ref(null)

    let debounceTimeout = null

    const sliderMax = 10000
    const sliderStyle = computed(() => {
      const percent = Math.min(100, Math.max(0, (budget.value / sliderMax) * 100))
      return {
        background: `linear-gradient(to right, #2563eb 0%, #2563eb ${percent}%, #e2e8f0 ${percent}%, #e2e8f0 100%)`
      }
    })

    const loadRecommendations = async () => {
      try {
        loading.value = true
        error.value = null
        result.value = await api.getRestockRecommendations(budget.value)
      } catch (err) {
        error.value = 'Failed to load restock recommendations: ' + err.message
      } finally {
        loading.value = false
      }
    }

    const onBudgetInput = () => {
      orderSuccess.value = null
      if (debounceTimeout) clearTimeout(debounceTimeout)
      debounceTimeout = setTimeout(() => {
        loadRecommendations()
      }, 300)
    }

    const placeOrder = async () => {
      try {
        placingOrder.value = true
        error.value = null
        const response = await api.createRestockOrder(budget.value)
        orderSuccess.value = response.order
        await loadRecommendations()
      } catch (err) {
        error.value = 'Failed to place restock order: ' + err.message
      } finally {
        placingOrder.value = false
      }
    }

    onMounted(loadRecommendations)

    onBeforeUnmount(() => {
      if (debounceTimeout) clearTimeout(debounceTimeout)
    })

    return {
      t,
      currencySymbol,
      budget,
      loading,
      error,
      result,
      placingOrder,
      orderSuccess,
      sliderStyle,
      onBudgetInput,
      placeOrder
    }
  }
}
</script>

<style scoped>
.budget-card {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 0.5rem;
  padding: 1.75rem;
}

.budget-label {
  color: #64748b;
  font-size: 0.875rem;
  font-weight: 600;
  text-transform: uppercase;
  letter-spacing: 0.5px;
}

.budget-value {
  font-size: 2.5rem;
  font-weight: 700;
  color: #0f172a;
  letter-spacing: -0.025em;
  margin-bottom: 0.5rem;
}

.budget-slider {
  -webkit-appearance: none;
  appearance: none;
  width: 100%;
  max-width: 600px;
  height: 8px;
  border-radius: 999px;
  outline: none;
  cursor: pointer;
}

.budget-slider::-webkit-slider-thumb {
  -webkit-appearance: none;
  appearance: none;
  width: 22px;
  height: 22px;
  border-radius: 50%;
  background: #2563eb;
  border: 3px solid #ffffff;
  box-shadow: 0 1px 4px rgba(0, 0, 0, 0.3);
  cursor: pointer;
}

.budget-slider::-moz-range-thumb {
  width: 22px;
  height: 22px;
  border-radius: 50%;
  background: #2563eb;
  border: 3px solid #ffffff;
  box-shadow: 0 1px 4px rgba(0, 0, 0, 0.3);
  cursor: pointer;
}

.place-order-btn {
  background: #2563eb;
  color: white;
  border: none;
  padding: 0.5rem 1.25rem;
  border-radius: 6px;
  font-weight: 600;
  font-size: 0.875rem;
  cursor: pointer;
  transition: background 0.2s ease;
}

.place-order-btn:hover:not(:disabled) {
  background: #1d4ed8;
}

.place-order-btn:disabled {
  background: #cbd5e1;
  cursor: not-allowed;
}

.empty-state {
  text-align: center;
  padding: 2rem;
  color: #64748b;
  font-size: 0.938rem;
}

.partial-tag {
  color: #ea580c;
  font-size: 0.75rem;
  font-weight: 600;
}

.success-banner {
  margin-top: 1rem;
  background: #d1fae5;
  border: 1px solid #a7f3d0;
  color: #065f46;
  padding: 0.875rem 1rem;
  border-radius: 8px;
  font-size: 0.938rem;
  display: flex;
  align-items: center;
  gap: 0.75rem;
}

.success-banner a {
  color: #065f46;
  font-weight: 600;
  text-decoration: underline;
}
</style>
