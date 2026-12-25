const products = window.PRODUCTS || [];
const cart = [];
const fmt = n => new Intl.NumberFormat('fa-IR').format(n);
const toast = (msg) => { const el=document.getElementById('toast'); el.textContent=msg; el.classList.add('show'); setTimeout(()=>el.classList.remove('show'),2200); };
function addToCart(id){const p=products.find(x=>x.id===Number(id));if(!p)return;const row=cart.find(x=>x.id===p.id);row?row.qty++:cart.push({...p,qty:1});renderCart();toast('محصول به سبد خرید اضافه شد.');}
function renderCart(){document.getElementById('cartCount').textContent=fmt(cart.reduce((s,x)=>s+x.qty,0));const wrap=document.getElementById('cartItems');if(!cart.length){wrap.innerHTML='<p class="empty-cart">سبد خرید شما خالی است.</p>';}else{wrap.innerHTML=cart.map(x=>`<div class="cart-item"><span>${x.name}<br><small>${fmt(x.price)} تومان × ${fmt(x.qty)}</small></span><button data-remove="${x.id}">حذف</button></div>`).join('');}document.getElementById('cartTotal').textContent=fmt(cart.reduce((s,x)=>s+x.price*x.qty,0))+' تومان';}
document.addEventListener('click',e=>{const add=e.target.closest('[data-id]');if(add)addToCart(add.dataset.id);const rem=e.target.closest('[data-remove]');if(rem){const i=cart.findIndex(x=>x.id===Number(rem.dataset.remove));if(i>-1)cart.splice(i,1);renderCart();}});
const drawer=document.getElementById('cartDrawer'),backdrop=document.getElementById('drawerBackdrop');
function openCart(){drawer.classList.add('open');backdrop.classList.add('show')}function closeCart(){drawer.classList.remove('open');backdrop.classList.remove('show')}
document.getElementById('cartBtn').onclick=openCart;document.getElementById('closeCart').onclick=closeCart;backdrop.onclick=closeCart;
document.getElementById('checkoutBtn').onclick=()=>toast('درگاه پرداخت در مرحله بعد متصل می‌شود.');
document.getElementById('searchToggle').onclick=()=>document.getElementById('searchBar').classList.toggle('show');
document.getElementById('accountBtn').onclick=()=>{window.location.href='/account';};
document.getElementById('menuToggle').onclick=()=>document.getElementById('mainNav').classList.toggle('show');
function filterProducts(category){document.querySelectorAll('.filter').forEach(b=>b.classList.toggle('active',b.dataset.filter===category));document.querySelectorAll('.product-card').forEach(c=>c.style.display=(category==='همه'||c.dataset.category===category)?'':'none');}
document.querySelectorAll('.filter').forEach(b=>b.onclick=()=>filterProducts(b.dataset.filter));
document.querySelectorAll('.category-card').forEach(b=>b.onclick=()=>{filterProducts(b.dataset.category);document.getElementById('shop').scrollIntoView({behavior:'smooth'});});
document.getElementById('searchInput').addEventListener('input',e=>{const q=e.target.value.trim();document.querySelectorAll('.product-card').forEach(c=>c.style.display=c.dataset.name.includes(q)?'':'none');});
const wholesaleForm=document.getElementById('wholesaleForm');if(wholesaleForm)wholesaleForm.addEventListener('submit',async e=>{e.preventDefault();const form=e.currentTarget;const data=Object.fromEntries(new FormData(form));const msg=document.getElementById('formMessage');try{const r=await fetch('/api/wholesale-request',{method:'POST',headers:{'Content-Type':'application/json','X-CSRFToken':data.csrf_token},body:JSON.stringify(data)});const result=await r.json();msg.textContent=result.message;if(result.ok)form.reset();}catch{msg.textContent='ارتباط با سرور برقرار نشد. لطفاً دوباره تلاش کنید.';}});
