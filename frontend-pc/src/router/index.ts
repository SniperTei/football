import { createRouter, createWebHistory, RouteRecordRaw } from 'vue-router'
import { useAuthStore } from '@/stores/auth'
import { ElMessage } from 'element-plus'

const routes: RouteRecordRaw[] = [
  {
    path: '/',
    redirect: '/dashboard'
  },
  {
    path: '/register',
    name: 'Register',
    component: () => import('@/views/Register.vue'),
    meta: { requiresAuth: false }
  },
  {
    path: '/',
    component: () => import('@/layouts/MainLayout.vue'),
    meta: { requiresAuth: false },
    children: [
      {
        path: 'dashboard',
        name: 'Dashboard',
        component: () => import('@/views/Dashboard.vue')
      },
      {
        path: 'teams',
        name: 'Teams',
        component: () => import('@/views/Teams.vue')
      },
      {
        path: 'teams/:id',
        name: 'TeamDetail',
        component: () => import('@/views/TeamDetail.vue')
      },
      {
        path: 'teams/:id/history',
        name: 'TeamHistory',
        component: () => import('@/views/TeamHistory.vue'),
        meta: { title: '球队历史战绩' }
      },
      {
        path: 'players',
        name: 'Players',
        component: () => import('@/views/Players.vue')
      },
      {
        path: 'players/:id',
        name: 'PlayerDetail',
        component: () => import('@/views/PlayerDetail.vue')
      },
      {
        path: 'matches',
        name: 'Matches',
        component: () => import('@/views/Matches.vue')
      },
      {
        path: 'matches/:id',
        name: 'MatchDetail',
        component: () => import('@/views/MatchDetail.vue')
      },
      {
        path: 'stats',
        name: 'Stats',
        component: () => import('@/views/Stats.vue')
      },
      {
        path: 'head-to-head',
        name: 'HeadToHead',
        component: () => import('@/views/HeadToHead.vue')
      },
      {
        path: 'worldcup',
        name: 'WorldCup',
        component: () => import('@/views/WorldCup.vue')
      },
      {
        path: 'chat',
        name: 'Chat',
        component: () => import('@/views/Chat.vue'),
        meta: { requiresAuth: true }
      },
      // 管理页面（需要登录）
      {
        path: 'admin/teams',
        name: 'AdminTeams',
        component: () => import('@/views/admin/Teams.vue'),
        meta: { requiresAuth: true }
      },
      {
        path: 'admin/players',
        name: 'AdminPlayers',
        component: () => import('@/views/admin/Players.vue'),
        meta: { requiresAuth: true }
      },
      {
        path: 'admin/matches',
        name: 'AdminMatches',
        component: () => import('@/views/admin/Matches.vue'),
        meta: { requiresAuth: true }
      }
    ]
  }
]

const router = createRouter({
  history: createWebHistory(),
  routes
})

// 路由守卫
router.beforeEach((to, from, next) => {
  const authStore = useAuthStore()

  // 登录弹窗挂在 MainLayout 里：冷启动直达受保护页时布局未挂载、弹窗无从显示，
  // next(false) 会白屏，此时需先回退到 dashboard（布局+弹窗所在）再弹登录
  const coldEntry = from.matched.length === 0

  // 检查是否是管理员路径
  const isAdminPath = to.path.startsWith('/admin/')

  // 如果访问管理员路径但不是管理员，阻止访问
  if (isAdminPath && !authStore.isAdmin) {
    if (!authStore.isAuthenticated) {
      // 未登录：显示登录弹窗
      authStore.showLoginDialog()
      sessionStorage.setItem('redirectPath', to.fullPath)
      next(coldEntry ? '/dashboard' : false)
    } else {
      // 已登录但不是管理员：检查是否是球队拥有者访问 /admin/matches
      const hasTeam = authStore.user?.my_team_id != null
      const isMatchesAdminPage = to.path === '/admin/matches'

      if (hasTeam && isMatchesAdminPage) {
        // 球队拥有者可以访问 /admin/matches
        next()
      } else {
        // 其他情况：没有权限
        ElMessage.error('您没有管理员权限')
        next('/dashboard')
      }
    }
    return
  }

  // 检查是否需要登录
  if (to.meta.requiresAuth && !authStore.isAuthenticated) {
    // 显示登录弹窗
    authStore.showLoginDialog()
    // 保存目标路由，登录后可以跳转回去
    sessionStorage.setItem('redirectPath', to.fullPath)
    // 冷启动直达时布局未挂载，回 dashboard 弹登录；应用内导航则停在当前页
    next(coldEntry ? '/dashboard' : false)
  } else {
    next()
  }
})

export default router
