//! async-nats's side of compare.cinch: `Connection::read_op`, which its client calls for every message,
//! over a stream held in memory. The loop is here and not in Cinch, so it pays for one call through the
//! route a reading of the stream.
//!
//! `connection`, `header`, `status` and `subject` are async-nats's own files, unchanged. What they take from
//! the rest of that crate is below: the types a message is handed over in are copied from its src/lib.rs
//! and src/client.rs, shortened (Copyright The NATS Authors, Apache License 2.0; NOTICE).
//! The JSON of INFO and CONNECT, which no case has, is any value.
pub mod clocks;

#[allow(dead_code, unused_imports)]
#[path = "async-nats/connection.rs"]
mod connection;
#[allow(dead_code, unused_imports)]
#[path = "async-nats/header.rs"]
pub mod header;
#[allow(dead_code)]
#[path = "async-nats/status.rs"]
pub mod status;
#[allow(dead_code)]
#[path = "async-nats/subject.rs"]
pub mod subject;

use bytes::Bytes;
use header::HeaderMap;
use portable_atomic::AtomicU64;
use status::StatusCode;
use std::hint::black_box;
use std::io;
use std::future::Future;
use std::pin::{pin, Pin};
use std::sync::Arc;
use std::task::{Context, Poll, Waker};
use subject::Subject;
use tokio::io::{AsyncRead, AsyncWrite, ReadBuf};

type ServerInfo = serde_json::Value;
type ConnectInfo = serde_json::Value;

#[allow(dead_code)]
#[derive(Debug)]
pub(crate) enum ServerOp {
    Ok,
    Info(Box<ServerInfo>),
    Ping,
    Pong,
    Error(ServerError),
    Message {
        sid: u64,
        subject: Subject,
        reply: Option<Subject>,
        payload: Bytes,
        headers: Option<HeaderMap>,
        status: Option<StatusCode>,
        description: Option<String>,
        length: usize,
    },
}

#[allow(dead_code)]
#[derive(Debug)]
pub(crate) enum ClientOp {
    Publish { subject: Subject, payload: Bytes, respond: Option<Subject>, headers: Option<HeaderMap> },
    Subscribe { sid: u64, subject: Subject, queue_group: Option<String> },
    Unsubscribe { sid: u64, max: Option<u64> },
    Ping,
    Pong,
    Connect(ConnectInfo),
}

#[allow(dead_code)]
#[derive(Debug)]
pub(crate) struct ServerError(String);

impl ServerError {
    fn new(error: String) -> ServerError {
        ServerError(error)
    }
}

#[derive(Default)]
pub(crate) struct Statistics {
    in_bytes: AtomicU64,
    out_bytes: AtomicU64,
}

#[allow(dead_code)]
pub(crate) fn is_valid_subject<T: AsRef<str>>(_: T) -> bool {
    unreachable!("reading a message does not ask it")
}

/// The rounds a launch makes: `PORTBENCH_ROUNDS`, else `default`.
pub fn rounds(default: i64) -> i64 {
    clocks::portbench_rounds(default)
}

/// A socket that has the whole stream ready.
struct Ready(Bytes);

impl AsyncRead for Ready {
    fn poll_read(mut self: Pin<&mut Self>, _: &mut Context<'_>, buf: &mut ReadBuf<'_>) -> Poll<io::Result<()>> {
        let n = buf.remaining().min(self.0.len());
        buf.put_slice(&self.0.split_to(n));
        Poll::Ready(Ok(()))
    }
}

impl AsyncWrite for Ready {
    fn poll_write(self: Pin<&mut Self>, _: &mut Context<'_>, _: &[u8]) -> Poll<io::Result<usize>> {
        Poll::Ready(Err(io::ErrorKind::Unsupported.into()))
    }
    fn poll_flush(self: Pin<&mut Self>, _: &mut Context<'_>) -> Poll<io::Result<()>> {
        Poll::Ready(Ok(()))
    }
    fn poll_shutdown(self: Pin<&mut Self>, _: &mut Context<'_>) -> Poll<io::Result<()>> {
        Poll::Ready(Ok(()))
    }
}

pub struct Work(Bytes);

pub fn work(stream: &[u8]) -> Work {
    Work(Bytes::copy_from_slice(stream))
}

/// What `ConnectOptions` sets when its user says nothing.
const READ_BUFFER_CAPACITY: usize = 65535;

/// Reads every message: one for each, and the bytes of its subject, its payload and its headers' names and values.
pub fn messages(w: &Work) -> io::Result<i64> {
    let mut from = connection::Connection::new(Box::new(Ready(w.0.clone())), READ_BUFFER_CAPACITY, Arc::new(Statistics::default()));
    let mut cx = Context::from_waker(Waker::noop());
    let mut total = 0;
    loop {
        let read = match pin!(from.read_op()).poll(&mut cx) {
            Poll::Ready(op) => op?,
            Poll::Pending => return Err(io::ErrorKind::WouldBlock.into()),
        };
        match black_box(read) {
            None => return Ok(total as i64),
            Some(ServerOp::Message { subject, payload, headers, .. }) => {
                total += 1 + subject.len() + payload.len();
                for (name, values) in headers.iter().flat_map(|h| h.iter()) {
                    total += values.iter().map(|v| AsRef::<str>::as_ref(name).len() + v.as_str().len()).sum::<usize>();
                }
            }
            Some(_) => return Err(io::ErrorKind::InvalidData.into()),
        }
    }
}
