frappe.pages["ai_chat"].on_page_load = function(wrapper) {
    let page = frappe.ui.make_app_page({
        parent: wrapper,
        title: "AI ERP 助手",
        card_layout: true,
        single_column: true,
    });

    // 添加主要内容区域
    let $container = $("<div class='ai-chat-container'></div>").appendTo(page.main);

    // 头部
    $container.append(`
        <div class="chat-header">
            <h2>🤖 AI ERP 助手</h2>
            <div class="status-indicator">
                <span class="status-dot"></span>
                <span class="status-text">在线</span>
            </div>
        </div>
    `);

    // 消息区域
    $container.append(`
        <div class="chat-messages" id="chat-messages">
            <div class="welcome-message">
                <h3>你好！我是AI ERP助手</h3>
                <p>我可以帮你处理以下业务：</p>
                <ul>
                    <li>查询商品、库存、客户信息</li>
                    <li>创建销售订单、采购订单</li>
                    <li>处理库存出入库</li>
                    <li>查询订单状态</li>
                </ul>
                <p style="font-size: 13px; opacity: 0.8;">示例："查询矿泉水库存" 或 "给张三超市创建销售订单"</p>
                <div class="quick-actions">
                    <button class="quick-btn" onclick="sendQuickMessage('查询矿泉水库存')">查询库存</button>
                    <button class="quick-btn" onclick="sendQuickMessage('查询张三超市')">查询客户</button>
                    <button class="quick-btn" onclick="sendQuickMessage('给张三超市创建销售订单，买10件矿泉水')">创建订单</button>
                    <button class="quick-btn" onclick="sendQuickMessage('入库50件矿泉水')">入库</button>
                </div>
            </div>
        </div>
    `);

    // 确认面板
    $container.append(`
        <div class="confirmation-panel" id="confirmation-panel">
            <div class="confirmation-content" id="confirmation-content"></div>
            <div class="confirmation-actions">
                <button class="btn btn-primary" id="btn-confirm">确认提交</button>
                <button class="btn btn-secondary" id="btn-cancel">取消</button>
            </div>
        </div>
    `);

    // 输入区域
    $container.append(`
        <div class="chat-input-area">
            <input type="text" id="message-input" placeholder="输入消息..." autocomplete="off">
            <button id="send-btn" onclick="sendMessage()">
                <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                    <path d="M22 2L11 13M22 2l-7 20-4-4-7 3 20-7z"/>
                </svg>
            </button>
        </div>
    `);

    // 添加样式
    let style = document.createElement('style');
    style.textContent = `
        .ai-chat-container {
            display: flex;
            flex-direction: column;
            height: 500px;
            background: white;
            border-radius: 12px;
            box-shadow: 0 4px 20px rgba(0,0,0,0.1);
            overflow: hidden;
            border: 1px solid #e2e8f0;
        }
        .chat-header {
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            color: white;
            padding: 14px 20px;
            display: flex;
            justify-content: space-between;
            align-items: center;
        }
        .chat-header h2 {
            font-size: 16px;
            margin: 0;
        }
        .status-indicator {
            display: flex;
            align-items: center;
            gap: 8px;
        }
        .status-dot {
            width: 8px;
            height: 8px;
            background: #4ade80;
            border-radius: 50%;
        }
        .status-text {
            font-size: 12px;
            opacity: 0.9;
        }
        .chat-messages {
            flex: 1;
            overflow-y: auto;
            padding: 16px;
            background: #f8fafc;
        }
        .message {
            display: flex;
            margin-bottom: 14px;
        }
        .message.user { justify-content: flex-end; }
        .message.assistant { justify-content: flex-start; }
        .message-avatar {
            width: 36px;
            height: 36px;
            border-radius: 50%;
            display: flex;
            align-items: center;
            justify-content: center;
            font-size: 16px;
            flex-shrink: 0;
        }
        .message.user .message-avatar {
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            color: white;
        }
        .message.assistant .message-avatar {
            background: #e2e8f0;
            color: #64748b;
        }
        .message-content {
            max-width: 70%;
            padding: 10px 14px;
            border-radius: 14px;
            margin: 0 8px;
            line-height: 1.5;
        }
        .message.user .message-content {
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            color: white;
            border-bottom-right-radius: 4px;
        }
        .message.assistant .message-content {
            background: white;
            color: #334155;
            border-bottom-left-radius: 4px;
            box-shadow: 0 1px 3px rgba(0,0,0,0.08);
        }
        .message.assistant .message-content.processing {
            background: #f0f9ff;
            border: 1px solid #bae6fd;
        }
        .welcome-message {
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            color: white;
            padding: 16px;
            border-radius: 10px;
            margin-bottom: 14px;
            text-align: center;
        }
        .welcome-message h3 { margin-bottom: 8px; font-size: 16px; }
        .welcome-message p { opacity: 0.9; margin-bottom: 8px; font-size: 13px; }
        .welcome-message ul { text-align: left; margin: 8px 0; padding-left: 20px; font-size: 13px; }
        .welcome-message li { margin: 4px 0; }
        .quick-actions {
            display: flex;
            flex-wrap: wrap;
            gap: 6px;
            margin-top: 12px;
            justify-content: center;
        }
        .quick-btn {
            padding: 6px 12px;
            background: rgba(255,255,255,0.2);
            border: 1px solid rgba(255,255,255,0.3);
            border-radius: 16px;
            color: white;
            font-size: 12px;
            cursor: pointer;
        }
        .quick-btn:hover { background: rgba(255,255,255,0.3); }
        .confirmation-panel {
            background: #fffbeb;
            border-top: 1px solid #fef3c7;
            padding: 14px 16px;
            display: none;
        }
        .confirmation-content {
            background: white;
            padding: 10px;
            border-radius: 6px;
            margin-bottom: 10px;
            border: 1px solid #fef3c7;
            font-size: 13px;
        }
        .confirmation-actions { display: flex; gap: 8px; }
        .btn {
            padding: 6px 16px;
            border-radius: 6px;
            border: none;
            font-size: 13px;
            cursor: pointer;
        }
        .btn-primary {
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            color: white;
        }
        .btn-secondary { background: #e2e8f0; color: #64748b; }
        .chat-input-area {
            padding: 12px 16px;
            background: white;
            border-top: 1px solid #e2e8f0;
            display: flex;
            gap: 10px;
        }
        #message-input {
            flex: 1;
            padding: 10px 14px;
            border: 1px solid #e2e8f0;
            border-radius: 20px;
            font-size: 13px;
            outline: none;
        }
        #message-input:focus { border-color: #667eea; }
        #send-btn {
            width: 40px;
            height: 40px;
            border-radius: 50%;
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            border: none;
            color: white;
            cursor: pointer;
            display: flex;
            align-items: center;
            justify-content: center;
        }
        .step-item {
            display: flex;
            align-items: flex-start;
            margin: 6px 0;
            padding: 6px 10px;
            background: white;
            border-radius: 6px;
            border-left: 3px solid #667eea;
            font-size: 12px;
        }
        .step-item.think {
            border-left-color: #8b5cf6;
            background: #faf5ff;
        }
        .step-item.action {
            border-left-color: #3b82f6;
            background: #eff6ff;
        }
        .step-item.observation {
            border-left-color: #10b981;
            background: #ecfdf5;
        }
        .step-item.answer {
            border-left-color: #667eea;
            background: white;
        }
        .step-item.success {
            border-left-color: #10b981;
            background: #ecfdf5;
        }
        .step-item.error {
            border-left-color: #ef4444;
            background: #fef2f2;
        }
        .step-item.running {
            animation: pulse 1.5s infinite;
        }
        @keyframes pulse {
            0%, 100% { opacity: 1; }
            50% { opacity: 0.6; }
        }
        .step-icon {
            margin-right: 8px;
            font-size: 14px;
            flex-shrink: 0;
        }
        .step-text {
            flex: 1;
            line-height: 1.4;
        }
        .step-detail {
            margin-top: 4px;
            padding: 4px 8px;
            background: rgba(0,0,0,0.03);
            border-radius: 4px;
            font-size: 11px;
            color: #64748b;
        }
        .steps-container {
            margin-top: 4px;
        }
        .final-answer {
            margin-top: 8px;
            padding-top: 8px;
            border-top: 1px dashed #e2e8f0;
        }
        /* Markdown 样式 */
        .markdown-body h1, .markdown-body h2, .markdown-body h3,
        .markdown-body h4, .markdown-body h5, .markdown-body h6 {
            margin-top: 12px 0 8px 0;
            font-weight: 600;
            line-height: 1.4;
        }
        .markdown-body h1 { font-size: 1.5em; }
        .markdown-body h2 { font-size: 1.3em; }
        .markdown-body h3 { font-size: 1.15em; }
        .markdown-body h4 { font-size: 1em; }
        .markdown-body p {
            margin: 8px 0;
            line-height: 1.6;
        }
        .markdown-body ul, .markdown-body ol {
            margin: 8px 0;
            padding-left: 24px;
        }
        .markdown-body li {
            margin: 4px 0;
            line-height: 1.5;
        }
        .markdown-body ul { list-style-type: disc; }
        .markdown-body ol { list-style-type: decimal; }
        .markdown-body strong {
            font-weight: 600;
        }
        .markdown-body em {
            font-style: italic;
        }
        .markdown-body code {
            background: #f1f5f9;
            padding: 2px 6px;
            border-radius: 4px;
            font-size: 0.9em;
            font-family: 'Courier New, monospace;
            color: #be185d;
        }
        .markdown-body pre {
            background: #1e293b;
            color: #e2e8f0;
            padding: 12px;
            border-radius: 6px;
            overflow-x: auto;
            margin: 8px 0;
        }
        .markdown-body pre code {
            background: transparent;
            color: inherit;
            padding: 0;
            color: #e2e8f0;
        }
        .markdown-body blockquote {
            border-left: 4px solid #667eea;
            padding-left: 12px;
            margin: 8px 0;
            color: #64748b;
            background: #f8fafc;
            padding: 8px 12px;
            border-radius: 0 6px 6px 0;
        }
        .markdown-body hr {
            border: none;
            border-top: 1px solid #e2e8f0;
            margin: 12px 0;
        }
        .markdown-body a {
            color: #667eea;
            text-decoration: underline;
        }
        @media (max-width: 600px) {
            .ai-chat-container { height: calc(100vh - 200px); }
            .message-content { max-width: 85%; }
        }
    `;
    document.head.appendChild(style);

    // 绑定事件
    document.getElementById('message-input').addEventListener('keypress', function(e) {
        if (e.keyCode === 13) sendMessage();
    });
    document.getElementById('btn-confirm').addEventListener('click', confirmAction);
    document.getElementById('btn-cancel').addEventListener('click', cancelAction);
};

let currentConversationId = null;
let waitingConfirmation = false;
let processingMsgId = null;

/**
 * 发送消息
 */
function sendMessage() {
    const input = document.getElementById('message-input');
    const message = input.value.trim();
    if (!message) return;

    input.value = '';
    appendMessage('user', message);
    
    // 显示处理中状态
    showProcessingMessage();

    frappe.call({
        method: 'ai_erp.api.chat.send_message',
        args: {
            message: message,
            conversation_id: currentConversationId
        },
        callback: function(r) {
            hideProcessingMessage();
            if (r.exc) {
                showError('处理出错: ' + (r.exc || '未知错误'));
                return;
            }
            const result = r.message;
            currentConversationId = result.conversation_id;
            
            // 直接显示最终消息（不再显示中间步骤）
            appendMessage('assistant', result.message);
            
            if (result.need_confirmation) {
                showConfirmationPanel(result.message);
                waitingConfirmation = true;
            } else {
                hideConfirmationPanel();
                waitingConfirmation = false;
            }
        },
        error: function(r) {
            hideProcessingMessage();
            let errorMsg = '请求失败，请稍后重试';
            if (r && r.message) {
                errorMsg = r.message;
            } else if (r && r.exc) {
                errorMsg = r.exc;
            }
            showError(errorMsg);
        }
    });
}

/**
 * 快捷发送消息
 */
function sendQuickMessage(msg) {
    document.getElementById('message-input').value = msg;
    sendMessage();
}

/**
 * 确认操作
 */
function confirmAction() {
    if (!currentConversationId || !waitingConfirmation) return;
    hideConfirmationPanel();
    
    showProcessingSteps();

    frappe.call({
        method: 'ai_erp.api.chat.confirm_action',
        args: { conversation_id: currentConversationId },
        callback: function(r) {
            waitingConfirmation = false;
            if (r.exc) {
                showError('确认失败: ' + (r.exc || '未知错误'));
                return;
            }
            const result = r.message;
            if (result.success) {
                displaySteps(result.steps || [], result.message);
            } else {
                showError('操作失败: ' + (result.error || '未知错误'));
            }
        },
        error: function() {
            showError('请求失败，请稍后重试');
        }
    });
}

/**
 * 取消操作
 */
function cancelAction() {
    if (!currentConversationId || !waitingConfirmation) return;
    hideConfirmationPanel();
    
    showProcessingSteps();

    frappe.call({
        method: 'ai_erp.api.chat.cancel_action',
        args: { conversation_id: currentConversationId },
        callback: function(r) {
            waitingConfirmation = false;
            if (r.exc) {
                showError('取消失败: ' + (r.exc || '未知错误'));
                return;
            }
            const result = r.message;
            displaySteps([], result.message || '操作已取消');
        },
        error: function() {
            showError('请求失败，请稍后重试');
        }
    });
}

/**
 * 显示处理中的步骤容器
 */
function showProcessingSteps() {
    hideProcessingMessage();
    
    processingMsgId = 'proc-' + Date.now();
    const container = document.getElementById('chat-messages');
    const messageDiv = document.createElement('div');
    messageDiv.className = 'message assistant';
    messageDiv.id = processingMsgId;
    messageDiv.innerHTML = `
        <div class="message-avatar">🤖</div>
        <div class="message-content processing">
            <div class="steps-container" id="steps-${processingMsgId}">
                <div class="step-item think running">
                    <span class="step-icon">🤔</span>
                    <span class="step-text">正在思考...</span>
                </div>
            </div>
        </div>
    `;
    container.appendChild(messageDiv);
    container.scrollTop = container.scrollHeight;
}

/**
 * 显示所有执行步骤
 */
function displaySteps(steps, finalAnswer) {
    if (!processingMsgId) {
        showProcessingSteps();
    }
    
    const stepsContainer = document.getElementById('steps-' + processingMsgId);
    const messageDiv = document.getElementById(processingMsgId);
    
    if (!stepsContainer || !messageDiv) {
        appendMessage('assistant', finalAnswer);
        return;
    }
    
    // 清空容器
    stepsContainer.innerHTML = '';
    
    // 添加每个步骤
    const stepIcons = {
        'think': '🤔',
        'action': '⚙️',
        'observation': '👁️',
        'answer': '💬'
    };
    
    const stepLabels = {
        'think': '思考',
        'action': '执行工具',
        'observation': '观察结果',
        'answer': '回答'
    };
    
    steps.forEach(function(step, index) {
        const stepDiv = document.createElement('div');
        stepDiv.className = 'step-item ' + step.type + ' ' + (step.status || 'completed');
        
        const icon = stepIcons[step.type] || '📌';
        const label = stepLabels[step.type] || step.type;
        
        let statusIcon = '';
        if (step.status === 'completed') {
            statusIcon = '✅';
        } else if (step.status === 'error') {
            statusIcon = '❌';
        } else if (step.status === 'running') {
            statusIcon = '⏳';
        }
        
        let detailHtml = '';
        if (step.detail && Object.keys(step.detail).length > 0) {
            // 只显示重要的详情
            const importantKeys = ['tool', 'error', 'preview'];
            const details = [];
            importantKeys.forEach(function(key) {
                if (step.detail[key]) {
                    let value = step.detail[key];
                    if (typeof value === 'object') {
                        value = JSON.stringify(value);
                    }
                    if (value.length > 100) {
                        value = value.substring(0, 100) + '...';
                    }
                    details.push(key + ': ' + value);
                }
            });
            if (details.length > 0) {
                detailHtml = '<div class="step-detail">' + details.join('<br>') + '</div>';
            }
        }
        
        stepDiv.innerHTML = `
            <span class="step-icon">${icon}</span>
            <div class="step-text">
                <div>${statusIcon} ${step.content}</div>
                ${detailHtml}
            </div>
        `;
        
        stepsContainer.appendChild(stepDiv);
    });
    
    // 添加最终回答
    if (finalAnswer) {
        const answerDiv = document.createElement('div');
        answerDiv.className = 'final-answer markdown-body';
        answerDiv.innerHTML = renderMarkdown(finalAnswer);
        stepsContainer.appendChild(answerDiv);
    }
    
    // 移除处理中样式
    const contentDiv = messageDiv.querySelector('.message-content');
    if (contentDiv) {
        contentDiv.classList.remove('processing');
    }
    
    // 滚动到底部
    const container = document.getElementById('chat-messages');
    container.scrollTop = container.scrollHeight;
    
    processingMsgId = null;
}

/**
 * 显示错误
 */
function showError(errorMsg) {
    if (!processingMsgId) {
        showProcessingSteps();
    }
    
    const stepsContainer = document.getElementById('steps-' + processingMsgId);
    const messageDiv = document.getElementById(processingMsgId);
    
    if (stepsContainer && messageDiv) {
        stepsContainer.innerHTML = `
            <div class="step-item error">
                <span class="step-icon">❌</span>
                <div class="step-text">
                    <div><strong>出错了</strong></div>
                    <div class="step-detail">${errorMsg.toString().replace(/\n/g, '<br>').substring(0, 500)}</div>
                </div>
            </div>
        `;
        
        const contentDiv = messageDiv.querySelector('.message-content');
        if (contentDiv) {
            contentDiv.classList.remove('processing');
            contentDiv.style.background = '#fef2f2';
            contentDiv.style.border = '1px solid #fecaca';
        }
    } else {
        appendMessage('assistant', '❌ ' + errorMsg);
    }
    
    // 滚动到底部
    const container = document.getElementById('chat-messages');
    container.scrollTop = container.scrollHeight;
    
    processingMsgId = null;
}

/**
 * 隐藏处理消息
 */
function hideProcessingMessage() {
    if (processingMsgId) {
        const el = document.getElementById(processingMsgId);
        if (el) el.remove();
        processingMsgId = null;
    }
}

/**
 * 添加消息
 */
function appendMessage(role, content) {
    const container = document.getElementById('chat-messages');
    const messageDiv = document.createElement('div');
    messageDiv.className = 'message ' + role;
    const contentHtml = role === 'assistant' ? renderMarkdown(content) : content.replace(/\n/g, '<br>');
    messageDiv.innerHTML = `
        <div class="message-avatar">${role === 'user' ? '👤' : '🤖'}</div>
        <div class="message-content ${role === 'assistant' ? 'markdown-body' : ''}">${contentHtml}</div>
    `;
    container.appendChild(messageDiv);
    container.scrollTop = container.scrollHeight;
}

/**
 * 格式化结果
 */
function formatResult(result) {
    if (!result) return '';
    const lines = [];
    if (result.doctype) lines.push('单据类型: ' + result.doctype);
    if (result.docname) lines.push('单据编号: ' + result.docname);
    if (result.customer) lines.push('客户: ' + result.customer);
    if (result.supplier) lines.push('供应商: ' + result.supplier);
    if (result.item_name) lines.push('商品: ' + result.item_name);
    if (result.qty) lines.push('数量: ' + result.qty);
    if (result.total) lines.push('金额: ¥' + result.total);
    return lines.join('\n');
}

/**
 * 显示确认面板
 */
function showConfirmationPanel(content) {
    document.getElementById('confirmation-content').innerHTML = renderMarkdown(content);
    document.getElementById('confirmation-panel').style.display = 'block';
    document.getElementById('chat-messages').scrollTop = document.getElementById('chat-messages').scrollHeight;
}

/**
 * 隐藏确认面板
 */
function hideConfirmationPanel() {
    document.getElementById('confirmation-panel').style.display = 'none';
}

/**
 * 轻量级Markdown渲染器
 * 支持：标题、粗体、斜体、列表、有序列表、代码块、行内代码、链接、换行
 */
function renderMarkdown(text) {
    if (!text) return '';
    
    // 先处理代码块，避免内部内容被解析
    const codeBlocks = [];
    text = text.replace(/```([\s\S]*?)```/g, function(match, code) {
        codeBlocks.push(code);
        return '\x00CODEBLOCK' + (codeBlocks.length - 1) + '\x00';
    });
    
    // 转义HTML特殊字符
    text = text.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
    
    // 标题 (# ## ###)
    text = text.replace(/^###### (.*$)/gm, '<h6>$1</h6>');
    text = text.replace(/^##### (.*$)/gm, '<h5>$1</h5>');
    text = text.replace(/^#### (.*$)/gm, '<h4>$1</h4>');
    text = text.replace(/^### (.*$)/gm, '<h3>$1</h3>');
    text = text.replace(/^## (.*$)/gm, '<h2>$1</h2>');
    text = text.replace(/^# (.*$)/gm, '<h1>$1</h1>');
    
    // 粗体 (**text**)
    text = text.replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>');
    
    // 斜体 (*text*)  - 注意要在粗体之后
    text = text.replace(/\*(.+?)\*/g, '<em>$1</em>');
    
    // 行内代码 (`code`)
    text = text.replace(/`([^`]+)`/g, '<code>$1</code>');
    
    // 链接 [text](url)
    text = text.replace(/\[([^\]]+)\]\(([^)]+)\)/g, '<a href="$2" target="_blank">$1</a>');
    
    // 无序列表 (- item 或 * item)
    text = text.replace(/^[-*] (.+)$/gm, '<li>$1</li>');
    // 包裹ul - 处理连续的li
    text = text.replace(/(<li>.*<\/li>\n?)+/g, function(match) {
        return '<ul>' + match + '</ul>';
    });
    
    // 有序列表 (1. item)
    text = text.replace(/^\d+\. (.+)$/gm, '<li>$1</li>');
    // 包裹ol - 处理连续的li（前面是数字开头的）
    text = text.replace(/(<li>.*<\/li>\n?)+/g, function(match) {
        // 检查是否已经被ul包裹
        if (match.indexOf('<ul>') !== -1 || match.indexOf('<ol>') !== -1) {
            return match;
        }
        return '<ol>' + match + '</ol>';
    });
    
    // 分割线 ---
    text = text.replace(/^---+$/gm, '<hr>');
    
    // 引用 > text
    text = text.replace(/^&gt; (.+)$/gm, '<blockquote>$1</blockquote>');
    
    // 段落和换行（空行分隔的段落）
    text = text.replace(/\n\n+/g, '</p><p>');
    
    // 处理代码块还原
    text = text.replace(/\x00CODEBLOCK(\d+)\x00/g, function(match, index) {
        const code = codeBlocks[parseInt(index)];
        return '<pre><code>' + code.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;') + '</code></pre>';
    });
    
    // 单个换行变成 <br>（不在列表/标题等块级元素内的）
    text = text.replace(/\n/g, '<br>');
    
    // 首尾添加p标签（如果没有块级元素的话）
    if (!text.startsWith('<h') && !text.startsWith('<ul') && !text.startsWith('<ol') && 
        !text.startsWith('<pre') && !text.startsWith('<blockquote') && !text.startsWith('<hr') &&
        !text.startsWith('<p')) {
        text = '<p>' + text + '</p>';
    }
    
    return text;
}
