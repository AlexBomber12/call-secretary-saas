use secretary::frame;
use tokio::io::AsyncWriteExt;
#[tokio::test]
async fn fragmented() {
    let (mut r, mut w) = tokio::io::duplex(1);
    tokio::spawn(async move {
        w.write_all(&[3, 0, 1, 55, 16, 0, 2, 1, 2, 0, 0, 0])
            .await
            .unwrap()
    });
    assert_eq!(frame(&mut r).await.unwrap(), (3, vec![55]));
    assert_eq!(frame(&mut r).await.unwrap(), (16, vec![1, 2]));
    assert_eq!(frame(&mut r).await.unwrap(), (0, vec![]));
    assert!(frame(&mut r).await.is_err());
}
