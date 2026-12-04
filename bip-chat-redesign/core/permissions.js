// Bip Chat — Core: Permissões
// Identificação do papel do usuário autenticado dentro de um grupo.
// CORREÇÃO do reconhecimento de OWNER: utiliza GroupMember.role (fonte de verdade do backend),
// em vez de comparar group.owner_id === currentUser.id (que falha por type mismatch número vs string).

export const getUserRole = (group, userId) => {
  if (!group || !group.members || !userId) return null;
  const member = group.members.find((m) => String(m.user_id) === String(userId));
  return member ? member.role : null;
};

export const isOwner = (group, userId) => {
  return getUserRole(group, userId) === 'OWNER';
};

export const isAdminOrOwner = (group, userId) => {
  const role = getUserRole(group, userId);
  return role === 'OWNER' || role === 'ADMIN';
};

export const isMember = (group, userId) => {
  return getUserRole(group, userId) !== null;
};

export const canManageChannels = (group, userId) => {
  return isOwner(group, userId);
};

export const canEditGroup = (group, userId) => {
  return isAdminOrOwner(group, userId);
};

export const canManageMembers = (group, userId) => {
  return isOwner(group, userId);
};

export const isDefaultChannel = (channel) => {
  return channel && channel.is_default === true;
};
