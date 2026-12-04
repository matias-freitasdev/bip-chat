// Bip Chat — Demo: Fixtures de dados demonstrativos
// ATENÇÃO: Estes dados são FICTÍCIOS e servem apenas para desenvolvimento isolado do frontend.
// NÃO utilizar como dados reais. A integração com o backend usa api/integrationAdapters.js.
// Os dados aqui refletem a estrutura dos contratos confirmados (confirmedContracts.js).

export const DEMO_CURRENT_USER = {
  id: 1,
  name: 'Usuário Demo',
  handle: '@demo',
  email: 'demo@bipchat.app',
  bio: 'Usuário de demonstração do Bip Chat Redesign.',
  customStatus: 'Explorando o novo frontend',
  avatarDataUrl: null,
  bannerDataUrl: null,
  accent: '#C29E73',
  hair: '#3A2A24',
  outfit: '#4F8A59',
};

export const DEMO_GROUPS = [
  {
    id: 'group-1',
    name: 'Clube da Trilha',
    description: 'Grupo aberto para combinar caminhadas leves, fotos da serra e notas de campo.',
    owner_id: 1,
    skin: '#6E4F43',
    hair: '#4F8A59',
    outfit: '#C29E73',
    created_at: '2026-01-10T00:00:00Z',
    members: [
      { id: 'm1', group_id: 'group-1', user_id: 1, role: 'OWNER', joined_at: '2026-01-10T00:00:00Z' },
      { id: 'm2', group_id: 'group-1', user_id: 2, role: 'ADMIN', joined_at: '2026-01-11T00:00:00Z' },
      { id: 'm3', group_id: 'group-1', user_id: 3, role: 'MEMBER', joined_at: '2026-01-12T00:00:00Z' },
      { id: 'm4', group_id: 'group-1', user_id: 4, role: 'MEMBER', joined_at: '2026-01-13T00:00:00Z' },
    ],
    channels: [
      { id: 'ch-1', group_id: 'group-1', conversation_id: 101, name: 'geral', topic: null, is_default: true, created_by: 1, created_at: '2026-01-10T00:00:00Z' },
      { id: 'ch-2', group_id: 'group-1', conversation_id: 102, name: 'planejamento', topic: 'Rotas e datas das próximas saídas', is_default: false, created_by: 1, created_at: '2026-01-15T00:00:00Z' },
      { id: 'ch-3', group_id: 'group-1', conversation_id: 103, name: 'fotografia', topic: 'Compartilhe suas fotos da serra', is_default: false, created_by: 1, created_at: '2026-01-20T00:00:00Z' },
    ],
  },
  {
    id: 'group-2',
    name: 'Estúdio de Design',
    description: 'Tipografia, sistemas visuais calmos e interfaces sem ruído.',
    owner_id: 2,
    skin: '#CFA67E',
    hair: '#6E4F43',
    outfit: '#D48A3A',
    created_at: '2026-02-28T00:00:00Z',
    members: [
      { id: 'm5', group_id: 'group-2', user_id: 2, role: 'OWNER', joined_at: '2026-02-28T00:00:00Z' },
      { id: 'm6', group_id: 'group-2', user_id: 1, role: 'MEMBER', joined_at: '2026-03-01T00:00:00Z' },
    ],
    channels: [
      { id: 'ch-4', group_id: 'group-2', conversation_id: 201, name: 'geral', topic: null, is_default: true, created_by: 2, created_at: '2026-02-28T00:00:00Z' },
      { id: 'ch-5', group_id: 'group-2', conversation_id: 202, name: 'review-visual', topic: 'Apresentar layouts para feedback', is_default: false, created_by: 2, created_at: '2026-03-05T00:00:00Z' },
    ],
  },
];

export const DEMO_DMS = [
  {
    id: 1,
    other_user_id: 2,
    other_username: 'Clara Vasconcelos',
    group_id: null,
    created_at: '2026-03-01T00:00:00Z',
    last_message_content: 'Testei os ícones orgânicos no painel lateral.',
    last_message_created_at: '2026-03-15T10:30:00Z',
  },
  {
    id: 2,
    other_user_id: 3,
    other_username: 'Rafael Monteiro',
    group_id: null,
    created_at: '2026-01-19T00:00:00Z',
    last_message_content: 'Organizando textos curtos, crônicas de viagem.',
    last_message_created_at: '2026-03-14T16:45:00Z',
  },
  {
    id: 3,
    other_user_id: 4,
    other_username: 'Beatriz Almeida',
    group_id: null,
    created_at: '2026-04-28T00:00:00Z',
    last_message_content: 'Interfaces sem ruído.',
    last_message_created_at: '2026-03-13T09:15:00Z',
  },
];

export const DEMO_MESSAGES = [
  { id: 1, sender_id: 2, conversation_id: 101, content: 'Quem topa uma caminhada leve no sábado às 7h?', created_at: '2026-03-15T08:40:00Z' },
  { id: 2, sender_id: 1, conversation_id: 101, content: 'Eu confirmo presença! Levo água e o caderno.', created_at: '2026-03-15T08:45:00Z' },
  { id: 3, sender_id: 3, conversation_id: 101, content: 'Testei os ícones orgânicos no painel lateral.', created_at: '2026-03-15T09:00:00Z' },
];

export const DEMO_FRIENDS = [
  { id: 'f1', requester_id: 1, addressee_id: 2, role: 'MEMBER', updated_at: '2026-02-01T00:00:00Z' },
  { id: 'f2', requester_id: 3, addressee_id: 1, role: 'MEMBER', updated_at: '2026-01-20T00:00:00Z' },
];

export const DEMO_NOTIFICATIONS = [
  { id: 'n1', title: 'Novo convite de grupo', message: 'Você foi convidado para o grupo "Estúdio de Design"', is_read: false, created_at: '2026-03-15T10:00:00Z' },
  { id: 'n2', title: 'Solicitação de amizade', message: 'Lucas Ferreira enviou uma solicitação de amizade.', is_read: false, created_at: '2026-03-14T09:00:00Z' },
];

export const DEMO_GROUP_INVITES = {
  received: [
    { id: 'inv-1', group_id: 'group-2', group_name: 'Estúdio de Design', inviter_name: 'Clara Vasconcelos', invitee_id: 1, status: 'pendente', created_at: '2026-03-15T10:00:00Z' },
  ],
  sent: [],
};

// Função auxiliar para inicializar o store com dados demo
export function loadDemoDataIntoStore(storeInstance) {
  storeInstance.setState({
    currentUser: DEMO_CURRENT_USER,
    isAuthenticated: true,
    groups: DEMO_GROUPS,
    dms: DEMO_DMS,
    friends: DEMO_FRIENDS,
    notifications: DEMO_NOTIFICATIONS,
    activeGroupId: DEMO_GROUPS[0]?.id || null,
    activeChannelId: DEMO_GROUPS[0]?.channels?.[0]?.id || null,
    messages: DEMO_MESSAGES,
  });
}
