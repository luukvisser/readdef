#define LIMIT 1
#define TWICE(a) \
    ((a) + (a))
struct frame {
    int n;
};
union bits { int i; };
enum kind { A };
typedef struct { int n; } name_t;
typedef struct foo {
    int n;
} foo_t;
typedef int (*callback_t)(int);
typedef unsigned long ul_t, *pul_t;
typedef int row_t[4];
static char *
pointer(void) {
    return 0;
}
void (*nested(int sig))(int) {
    return 0;
}
int old_style(a, b)
    int a;
    char *b;
{
    return a;
}
__attribute__((unused)) static void attributed(void) {}
int (parenthesised)(void) { return 0; }
API_EXPORT int exported(void) { return 0; }
