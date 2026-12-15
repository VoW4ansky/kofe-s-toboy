const cartButton = document.querySelector('.cart-button');
const cartCount = document.querySelector('.cart-count');
const cartDrawer = document.querySelector('.cart-drawer');
const cartOverlay = document.querySelector('.cart-overlay');
const cartItems = document.querySelector('.cart-items');
const cartTotal = document.querySelector('.cart-total strong');
const checkoutButton = document.querySelector('.checkout-button');
const productGrid = document.querySelector('.product-grid');
const customizeDialog = document.querySelector('.customize-dialog');
const customizeForm = document.querySelector('.customize-form');
const customizeProduct = document.querySelector('.customize-product');
const customizePrice = document.querySelector('.customize-price');
const toast = document.querySelector('.toast');
let toastTimer;
let pendingProduct = null;
let cartData = [];
let cartWasRepaired = false;
try {
  const storedCart = localStorage.getItem('morning-cart');
  cartData = storedCart ? JSON.parse(storedCart) : [];
  if (!Array.isArray(cartData)) {
    cartData = [];
    cartWasRepaired = true;
  }
} catch {
  cartData = [];
  cartWasRepaired = true;
}
let cart = [];
cartData.forEach((item) => {
  if (!item || typeof item !== 'object' || Array.isArray(item)) {
    cartWasRepaired = true;
    return;
  }

  const price = Number(item.price);
  const quantity = Number(item.quantity);
  if (
    !/^\d+$/.test(String(item.id)) ||
    item.price === null ||
    item.price === '' ||
    (typeof item.price !== 'number' && typeof item.price !== 'string') ||
    !Number.isFinite(price) ||
    price < 0 ||
    !Number.isInteger(quantity) ||
    quantity < 1 ||
    quantity > 20 ||
    typeof item.name !== 'string' ||
    typeof item.image !== 'string'
  ) {
    cartWasRepaired = true;
    return;
  }

  cart.push({
    ...item,
    id: String(item.id),
    price,
    quantity,
    key: typeof item.key === 'string' ? item.key : String(item.id),
    customization: typeof item.customization === 'string' ? item.customization : '',
    options: item.options && typeof item.options === 'object' && !Array.isArray(item.options)
      ? item.options
      : {},
  });
});
if (cart.length !== cartData.length) cartWasRepaired = true;

function applyCategoryFilter(category) {
  document.querySelectorAll('.product-card').forEach((card) => {
    card.hidden = Boolean(category) && card.dataset.category !== category;
  });
  document.querySelectorAll('.filter').forEach((filter) => {
    filter.classList.toggle('active', new URL(filter.href).searchParams.get('category') === category);
  });
}

applyCategoryFilter(new URLSearchParams(window.location.search).get('category'));
document.querySelectorAll('.filter').forEach((filter) => {
  filter.addEventListener('click', (event) => {
    if (event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    const url = new URL(filter.href);
    window.history.pushState({}, '', `${url.pathname}${url.search}`);
    applyCategoryFilter(url.searchParams.get('category'));
    requestAnimationFrame(() => {
      productGrid.scrollIntoView({
        behavior: window.matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth',
        block: 'start',
      });
    });
  });
});
window.addEventListener('popstate', () => {
  applyCategoryFilter(new URLSearchParams(window.location.search).get('category'));
});

function saveCart() {
  localStorage.setItem('morning-cart', JSON.stringify(cart));
}

function openCart() {
  cartDrawer.classList.add('open');
  cartOverlay.classList.add('open');
  cartDrawer.setAttribute('aria-hidden', 'false');
  cartOverlay.setAttribute('aria-hidden', 'false');
  cartButton.setAttribute('aria-expanded', 'true');
}

function closeCart() {
  cartDrawer.classList.remove('open');
  cartOverlay.classList.remove('open');
  cartDrawer.setAttribute('aria-hidden', 'true');
  cartOverlay.setAttribute('aria-hidden', 'true');
  cartButton.setAttribute('aria-expanded', 'false');
}

function renderCart() {
  const count = cart.reduce((sum, item) => sum + item.quantity, 0);
  const total = cart.reduce((sum, item) => sum + item.price * item.quantity, 0);

  cartCount.textContent = count;
  cartCount.classList.toggle('visible', count > 0);
  cartTotal.textContent = `${Math.round(total)} ₽`;
  checkoutButton.disabled = cart.length === 0;

  if (!cart.length) {
    cartItems.innerHTML = '<p class="cart-empty">Корзина пока пуста</p>';
    return;
  }

  cartItems.innerHTML = cart.map((item) => `
    <article class="cart-item" data-key="${escapeHtml(item.key || String(item.id))}">
      <img src="${escapeHtml(item.image)}" alt="${escapeHtml(item.name)}">
      <div>
        <p class="cart-item-name">${escapeHtml(item.name)}</p>
        ${item.customization ? `<p class="cart-item-options">${escapeHtml(item.customization)}</p>` : ''}
        <span class="cart-item-price">${Math.round(item.price)} ₽</span>
        <div class="cart-actions">
          <button class="quantity-button" type="button" data-action="decrease" aria-label="Уменьшить количество">−</button>
          <span>${item.quantity}</span>
          <button class="quantity-button" type="button" data-action="increase" aria-label="Увеличить количество">+</button>
          <button class="cart-remove" type="button" data-action="remove">Удалить</button>
        </div>
      </div>
      <strong>${Math.round(item.price * item.quantity)} ₽</strong>
    </article>
  `).join('');
}

function escapeHtml(value) {
  return String(value).replace(/[&<>"']/g, (character) => ({
    '&': '&amp;',
    '<': '&lt;',
    '>': '&gt;',
    '"': '&quot;',
    "'": '&#39;',
  })[character]);
}

function showToast(message, duration = 1800) {
  toast.textContent = message;
  toast.classList.add('show');
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => toast.classList.remove('show'), duration);
}

function addToCart(product, options = {}) {
  const customization = (options.labels || []).join(' · ');
  const key = `${product.id}-${options.key || 'default'}`;
  const existing = cart.find((item) => (item.key || String(item.id)) === key);

  if (existing) {
    if (existing.quantity >= 20) {
      showToast('Максимум 20 порций одного варианта');
      return;
    }
    existing.quantity += 1;
  } else {
    cart.push({
      key,
      id: product.id,
      name: product.name,
      price: product.price + (options.extra || 0),
      image: product.image,
      customization,
      options: options.values || {},
      quantity: 1,
    });
  }

  saveCart();
  renderCart();
  showToast(`${product.name} добавлен в корзину`);
}

function selectedExtra(select) {
  return Number(select.selectedOptions[0].dataset.extra || 0);
}

function updateCustomizePrice() {
  const size = customizeForm.elements.size;
  const milk = customizeForm.elements.milk;
  const syrup = customizeForm.elements.syrup;
  const shot = customizeForm.elements.extraShot;
  const extra = selectedExtra(size) +
    (milk.disabled ? 0 : selectedExtra(milk)) +
    (syrup.disabled ? 0 : selectedExtra(syrup)) +
    (shot.checked ? Number(shot.dataset.extra) : 0);
  customizePrice.textContent = `${Math.round(pendingProduct.price + extra)} ₽`;
}

function openCustomize(product) {
  pendingProduct = product;
  customizeForm.reset();
  const isEspresso = product.name.toLocaleLowerCase('ru').includes('эспрессо');
  customizeForm.elements.milk.disabled = isEspresso;
  customizeForm.elements.syrup.disabled = isEspresso;
  document.querySelector('.milk-field').hidden = isEspresso;
  document.querySelector('.syrup-field').hidden = isEspresso;
  customizeProduct.textContent = product.name;
  updateCustomizePrice();
  customizeDialog.showModal();
}

document.querySelectorAll('.add-button').forEach((button) => {
  button.addEventListener('click', () => {
    const product = {
      id: button.dataset.id,
      name: button.dataset.name,
      price: Number(button.dataset.price),
      image: button.dataset.image,
    };

    if (button.dataset.category === 'coffee') {
      openCustomize(product);
    } else {
      addToCart(product);
    }
  });
});

customizeForm.addEventListener('change', updateCustomizePrice);
customizeForm.addEventListener('submit', (event) => {
  event.preventDefault();
  if (!pendingProduct) return;

  const size = customizeForm.elements.size;
  const milk = customizeForm.elements.milk;
  const syrup = customizeForm.elements.syrup;
  const shot = customizeForm.elements.extraShot;
  const isEspresso = pendingProduct.name.toLocaleLowerCase('ru').includes('эспрессо');
  const labels = [`${size.value} мл`];
  if (!isEspresso) {
    labels.push(milk.value);
    if (syrup.value !== 'Без сиропа') labels.push(`Сироп: ${syrup.value.toLowerCase()}`);
  }
  if (shot.checked) labels.push('Дополнительный шот');

  const extra = selectedExtra(size) +
    (isEspresso ? 0 : selectedExtra(milk) + selectedExtra(syrup)) +
    (shot.checked ? Number(shot.dataset.extra) : 0);
  const key = [size.value, isEspresso ? 'espresso' : milk.value, isEspresso ? '' : syrup.value, shot.checked].join('|');
  addToCart(pendingProduct, {
    key,
    labels,
    extra,
    values: {
      size: size.value,
      milk: milk.value,
      syrup: syrup.value,
      extraShot: shot.checked,
    },
  });
  customizeDialog.close();
  pendingProduct = null;
});

document.querySelector('.customize-close').addEventListener('click', () => customizeDialog.close());
customizeDialog.addEventListener('click', (event) => {
  if (event.target === customizeDialog) customizeDialog.close();
});
customizeDialog.addEventListener('close', () => {
  pendingProduct = null;
});

cartItems.addEventListener('click', (event) => {
  const actionButton = event.target.closest('[data-action]');
  if (!actionButton) return;

  const itemElement = actionButton.closest('.cart-item');
  const item = cart.find((entry) => (entry.key || String(entry.id)) === itemElement.dataset.key);
  if (!item) return;

  if (actionButton.dataset.action === 'increase' && item.quantity >= 20) {
    showToast('Максимум 20 порций одного варианта');
    return;
  }
  if (actionButton.dataset.action === 'increase') item.quantity += 1;
  if (actionButton.dataset.action === 'decrease') item.quantity -= 1;
  if (actionButton.dataset.action === 'remove') item.quantity = 0;
  cart = cart.filter((entry) => entry.quantity > 0);
  saveCart();
  renderCart();
});

cartButton.addEventListener('click', openCart);
document.querySelector('.cart-close').addEventListener('click', closeCart);
cartOverlay.addEventListener('click', closeCart);
document.addEventListener('keydown', (event) => {
  if (event.key === 'Escape') closeCart();
});

checkoutButton.addEventListener('click', async () => {
  if (!cart.length) return;
  const checkoutUrl = cartButton.dataset.checkoutUrl;
  if (!checkoutUrl) {
    showToast('Предзаказ в демо-версии недоступен');
    return;
  }

  const csrfToken = document.querySelector('.csrf-token-form [name=csrfmiddlewaretoken]')?.value;
  checkoutButton.disabled = true;
  checkoutButton.textContent = 'Переходим к оплате…';
  try {
    const response = await fetch(checkoutUrl, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'X-CSRFToken': csrfToken,
      },
      body: JSON.stringify({
        items: cart.map((item) => ({
          product_id: Number(item.id),
          quantity: item.quantity,
          options: item.options || {},
        })),
      }),
    });
    const result = await response.json();
    if (response.status === 401) {
      window.location.assign(cartButton.dataset.loginUrl);
      return;
    }
    if (!response.ok) {
      showToast(result.error || 'Не удалось оформить заказ', 4000);
      return;
    }
    window.location.assign(result.redirect_url);
  } catch {
    showToast('Не удалось связаться с сервером. Попробуйте ещё раз.', 4000);
  } finally {
    checkoutButton.textContent = 'Оформить заказ';
    checkoutButton.disabled = cart.length === 0;
  }
});

renderCart();
if (cartWasRepaired) {
  saveCart();
  showToast('Некорректные позиции удалены из корзины. Добавьте товары снова.', 4000);
}
