#define _GNU_SOURCE
#include <dlfcn.h>
#include <sys/socket.h>
#include <netinet/in.h>
#include <errno.h>
static int allowed(const struct sockaddr *addr,socklen_t n) {
 if (!addr) return 1;
 return n>=sizeof(struct sockaddr_in) && addr->sa_family==AF_INET &&
        (ntohl(((const struct sockaddr_in*)addr)->sin_addr.s_addr)==INADDR_LOOPBACK);
}
int bind(int f,const struct sockaddr *a,socklen_t n) {
 if(!allowed(a,n)) {errno=EPERM;return -1;}
 int (*real)(int,const struct sockaddr*,socklen_t)=dlsym(RTLD_NEXT,"bind");
 return real(f,a,n);
}
int connect(int f,const struct sockaddr *a,socklen_t n) {
 if(!allowed(a,n)) {errno=EPERM;return -1;}
 int (*real)(int,const struct sockaddr*,socklen_t)=dlsym(RTLD_NEXT,"connect");
 return real(f,a,n);
}
ssize_t sendto(int f,const void *b,size_t l,int flags,const struct sockaddr *a,socklen_t n) {
 if(!allowed(a,n)) {errno=EPERM;return -1;}
 ssize_t (*real)(int,const void*,size_t,int,const struct sockaddr*,socklen_t)=dlsym(RTLD_NEXT,"sendto");
 return real(f,b,l,flags,a,n);
}
ssize_t sendmsg(int f,const struct msghdr *m,int flags) {
 if(m&&!allowed(m->msg_name,m->msg_namelen)) {errno=EPERM;return -1;}
 ssize_t (*real)(int,const struct msghdr *,int)=dlsym(RTLD_NEXT,"sendmsg");
 return real(f,m,flags);
}
